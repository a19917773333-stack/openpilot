#include "selfdrive/pandad/pandad.h"
#include <array>
#include "openpilot/cereal/messaging/messaging.h"
#include "common/swaglog.h"

void PandaSafety::configureSafetyMode(bool is_onroad) {
  if (is_onroad && !safety_configured_) {
    updateMultiplexingMode();

    auto car_params = fetchCarParams();
    if (!car_params.empty()) {
      LOGW("got %lu bytes CarParams", car_params[0].size());
      LOGW("got %lu bytes CarParamsSP", car_params[1].size());
      setSafetyMode(car_params);
      safety_configured_ = true;
    }
  } else if (!is_onroad) {
    initialized_ = false;
    safety_configured_ = false;
    log_once_ = false;
  }
}

void PandaSafety::updateMultiplexingMode() {
  // Initialize to ELM327 without OBD multiplexing for initial fingerprinting
  if (!initialized_) {
    prev_obd_multiplexing_ = false;
    panda_->set_safety_model(cereal::CarParams::SafetyModel::ELM327, 1U);
    initialized_ = true;
  }

  // Switch between multiplexing modes based on the OBD multiplexing request
  bool obd_multiplexing_requested = params_.getBool("ObdMultiplexingEnabled");
  if (obd_multiplexing_requested != prev_obd_multiplexing_) {
    const uint16_t safety_param = obd_multiplexing_requested ? 0U : 1U;
    panda_->set_safety_model(cereal::CarParams::SafetyModel::ELM327, safety_param);
    prev_obd_multiplexing_ = obd_multiplexing_requested;
    params_.putBool("ObdMultiplexingChanged", true);
  }
}

// TODO-SP: Use structs instead of vector
std::vector<std::string> PandaSafety::fetchCarParams() {
  if (!params_.getBool("FirmwareQueryDone")) {
    return {};
  }

  if (!log_once_) {
    LOGW("Finished FW query, Waiting for params to set safety model");
    log_once_ = true;
  }

  if (!params_.getBool("ControlsReady")) {
    return {};
  }

  std::string car_params = params_.get("CarParams");
  std::string car_params_sp = params_.get("CarParamsSP");
  if (car_params.empty() || car_params_sp.empty()) {
    return {};
  }
  return {car_params, car_params_sp};
}

// TODO-SP: Use structs instead of vector
void PandaSafety::setSafetyMode(const std::vector<std::string> &params_string) {
  AlignedBuffer aligned_buf;
  AlignedBuffer aligned_buf_sp;

  capnp::FlatArrayMessageReader cmsg(aligned_buf.align(params_string[0].data(), params_string[0].size()));
  cereal::CarParams::Reader car_params = cmsg.getRoot<cereal::CarParams>();

  capnp::FlatArrayMessageReader cmsg_sp(aligned_buf_sp.align(params_string[1].data(), params_string[1].size()));
  cereal::CarParamsSP::Reader car_params_sp = cmsg_sp.getRoot<cereal::CarParamsSP>();

  auto safety_configs = car_params.getSafetyConfigs();
  uint16_t alternative_experience = car_params.getAlternativeExperience();
  uint16_t safety_param_sp = car_params_sp.getSafetyParam();

  cereal::CarParams::SafetyModel safety_model = safety_configs[0].getSafetyModel();
  uint16_t safety_param = safety_configs[0].getSafetyParam();

  const std::string car_fingerprint = car_params.getCarFingerprint();
  tesla_dms_vehicle_supported_ = safety_model == cereal::CarParams::SafetyModel::TESLA &&
      (car_fingerprint == "TESLA_MODEL_3" || car_fingerprint == "TESLA_MODEL_Y");
  LOGW("setting safety model: %d, param: %d, alternative experience: %d, param_sp: %d", (int)safety_model, safety_param, alternative_experience, safety_param_sp);
  panda_->set_alternative_experience(alternative_experience, safety_param_sp);
  panda_->set_safety_model(safety_model, safety_param);
}

bool PandaSafety::getOffroadMode() {
  auto offroad_mode = params_.getBool("OffroadMode");
  return offroad_mode;
}

void PandaSafety::sendTeslaServiceModeFrame() {
  MessageBuilder msg;
  auto evt = msg.initEvent();
  auto can_sends = evt.initSendcan(1);
  can_sends[0].setAddress(0x339);
  can_sends[0].setSrc(1);
  const std::array<uint8_t, 8> payload = {0U, 0U, 0U, 0U, 0U, 0x80U, 0U, 0U};
  can_sends[0].setDat(kj::arrayPtr(payload.data(), payload.size()));
  panda_->can_send(evt.getSendcan());
}

void PandaSafety::processTeslaServiceModeRequest(bool allow) {
  if (!allow) {
    if (service_mode_active_) {
      params_.putBool("TeslaServiceModeRequest", false);
      service_mode_active_ = false;
      service_mode_frames_remaining_ = 0;
      service_mode_cleanup_frames_ = 0;
      LOGW("Tesla service mode request aborted on-road");
    }
    return;
  }

  if (!service_mode_active_) {
    if (!params_.getBool("TeslaServiceModeRequest")) {
      return;
    }
    // Only the fixed 0x339 payload is allowed in this temporary noOutput mode.
    panda_->set_safety_model(cereal::CarParams::SafetyModel::NO_OUTPUT, 2U);
    service_mode_active_ = true;
    service_mode_start_delay_frames_ = 3;
    service_mode_frames_remaining_ = 4;
    service_mode_tx_divider_ = 0;
    service_mode_cleanup_frames_ = 0;
    LOGW("Tesla service mode request armed on CAN2/Vcan");
    return;
  }

  if (service_mode_start_delay_frames_ > 0) {
    service_mode_start_delay_frames_--;
    return;
  }

  if (service_mode_frames_remaining_ > 0) {
    service_mode_tx_divider_++;
    if (service_mode_tx_divider_ >= 2) {  // 50 Hz from the 100 Hz pandad loop
      service_mode_tx_divider_ = 0;
      sendTeslaServiceModeFrame();
      service_mode_frames_remaining_--;
      if (service_mode_frames_remaining_ == 0) {
        service_mode_cleanup_frames_ = 3;
      }
    }
    return;
  }

  if (service_mode_cleanup_frames_ > 0) {
    service_mode_cleanup_frames_--;
    if (service_mode_cleanup_frames_ == 0) {
      panda_->set_safety_model(cereal::CarParams::SafetyModel::NO_OUTPUT);
      params_.putBool("TeslaServiceModeRequest", false);
      service_mode_active_ = false;
      LOGW("Tesla service mode request sent: 0x339 x4 on CAN2/Vcan");
    }
  }
}

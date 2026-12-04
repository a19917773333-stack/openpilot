#pragma once

#include <string>

#include "common/params.h"
#include "selfdrive/pandad/panda.h"

void pandad_main_thread(std::string serial);

// deprecated devices
static const std::vector<cereal::PandaState::PandaType> SUPPORTED_PANDA_TYPES = {
  cereal::PandaState::PandaType::RED_PANDA,
  cereal::PandaState::PandaType::TRES,
  cereal::PandaState::PandaType::CUATRO,
};


class PandaSafety {
public:
  PandaSafety(Panda *panda) : panda_(panda) {}
  void configureSafetyMode(bool is_onroad);
  bool getOffroadMode();
  bool supportsTeslaDriverMonitoring() const { return tesla_dms_vehicle_supported_; }
  void processTeslaServiceModeRequest(bool allow);

private:
  void sendTeslaServiceModeFrame();
  void updateMultiplexingMode();
  std::vector<std::string> fetchCarParams();
  void setSafetyMode(const std::vector<std::string> &params_string);

  bool service_mode_active_ = false;
  int service_mode_start_delay_frames_ = 0;
  int service_mode_frames_remaining_ = 0;
  int service_mode_tx_divider_ = 0;
  int service_mode_cleanup_frames_ = 0;

  bool initialized_ = false;
  bool log_once_ = false;
  bool safety_configured_ = false;
  bool prev_obd_multiplexing_ = false;
  bool tesla_dms_vehicle_supported_ = false;
  Panda *panda_;
  Params params_;
};

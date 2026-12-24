#pragma once

#include <stdbool.h>
#include "driver/i2c_master.h"

i2c_master_bus_handle_t bsp_init(void);
void bsp_report(bool ready, const char *message);

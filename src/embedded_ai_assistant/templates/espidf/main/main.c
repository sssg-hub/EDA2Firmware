#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "board_pins.h"
#include "bsp.h"
#include "bme280.h"

static const char *TAG = "eda2firmware";

void app_main(void)
{
    i2c_master_bus_handle_t bus = bsp_init();
    i2c_master_dev_handle_t sensor = bme280_attach(bus, BOARD_I2C_ADDRESS);
    ESP_LOGI(TAG, "SDA=%d SCL=%d BME280=0x%02X", BOARD_I2C_SDA, BOARD_I2C_SCL,
             BOARD_I2C_ADDRESS);

    while (true) {
        uint8_t id = 0;
        esp_err_t err = i2c_master_probe(bus, BOARD_I2C_ADDRESS, 100);
        if (err == ESP_ERR_NOT_FOUND) {
            ESP_LOGW(TAG, "no ACK at 0x%02X", BOARD_I2C_ADDRESS);
            bsp_report(false, "sensor:no_ack\r\n");
        } else {
            if (err == ESP_OK) {
                err = bme280_read_id(sensor, &id);
            }
            if (err != ESP_OK) {
                ESP_LOGW(TAG, "I2C error %s", esp_err_to_name(err));
                bsp_report(false, "sensor:io_error\r\n");
            } else if (id != BME280_CHIP_ID) {
                ESP_LOGW(TAG, "unexpected chip ID 0x%02X", id);
                bsp_report(false, "sensor:wrong_id\r\n");
            } else {
                ESP_LOGI(TAG, "BME280 ID 0x%02X", id);
                bsp_report(true, "sensor:ok\r\n");
            }
        }
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

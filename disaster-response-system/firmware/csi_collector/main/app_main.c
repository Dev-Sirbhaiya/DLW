/**
 * Disaster Response ESP32 CSI Collector
 *
 * Based on espressif/esp-csi (Apache-2.0)
 * Collects WiFi Channel State Information and sends to backend via TCP.
 *
 * Setup:
 *   idf.py menuconfig  ->  "CSI Collector Configuration"
 *   Set NODE_ID, SERVER_IP, SERVER_PORT, WIFI_SSID, WIFI_PASSWORD
 *
 *   idf.py -p /dev/ttyUSB0 flash monitor
 */

#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "freertos/event_groups.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_log.h"
#include "nvs_flash.h"
#include "esp_netif.h"

#include "csi_collect.h"
#include "tcp_sender.h"

static const char    *TAG         = "APP_MAIN";
static EventGroupHandle_t s_wifi_event_group;
#define WIFI_CONNECTED_BIT BIT0

static QueueHandle_t s_csi_queue;

/* ─── WiFi event handler ─────────────────────────────────────────────────── */
static void wifi_event_handler(void *arg, esp_event_base_t event_base,
                                int32_t event_id, void *event_data)
{
    if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        ESP_LOGW(TAG, "WiFi disconnected — retrying...");
        esp_wifi_connect();
        xEventGroupClearBits(s_wifi_event_group, WIFI_CONNECTED_BIT);
    } else if (event_base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *event = (ip_event_got_ip_t *)event_data;
        ESP_LOGI(TAG, "Got IP: " IPSTR, IP2STR(&event->ip_info.ip));
        xEventGroupSetBits(s_wifi_event_group, WIFI_CONNECTED_BIT);
    }
}

static void wifi_init_sta(void)
{
    s_wifi_event_group = xEventGroupCreate();

    esp_netif_create_default_wifi_sta();

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));

    esp_event_handler_instance_t inst_any, inst_got_ip;
    ESP_ERROR_CHECK(esp_event_handler_instance_register(
        WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL, &inst_any));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(
        IP_EVENT, IP_EVENT_STA_GOT_IP, &wifi_event_handler, NULL, &inst_got_ip));

    wifi_config_t wifi_cfg = {
        .sta = {
            .ssid     = CONFIG_WIFI_SSID,
            .password = CONFIG_WIFI_PASSWORD,
            .threshold.authmode = WIFI_AUTH_WPA2_PSK,
        },
    };

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_cfg));
    ESP_ERROR_CHECK(esp_wifi_start());

    ESP_LOGI(TAG, "Connecting to WiFi SSID: %s ...", CONFIG_WIFI_SSID);

    /* Wait for connection */
    EventBits_t bits = xEventGroupWaitBits(
        s_wifi_event_group, WIFI_CONNECTED_BIT,
        pdFALSE, pdFALSE, portMAX_DELAY);

    if (bits & WIFI_CONNECTED_BIT) {
        ESP_LOGI(TAG, "WiFi connected.");
    }
}

/* ─── Main entry point ───────────────────────────────────────────────────── */
void app_main(void)
{
    ESP_LOGI(TAG, "=== Disaster Response CSI Collector ===");
    ESP_LOGI(TAG, "Node ID: %d | Server: %s:%d",
             CONFIG_NODE_ID, CONFIG_SERVER_IP, CONFIG_SERVER_PORT);

    /* NVS init */
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);

    /* Network init */
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    /* Connect to WiFi */
    wifi_init_sta();

    /* CSI packet queue: 50 packets deep */
    s_csi_queue = xQueueCreate(50, sizeof(csi_packet_t));
    if (!s_csi_queue) {
        ESP_LOGE(TAG, "Failed to create CSI queue!");
        return;
    }

    /* Initialize TCP sender */
    tcp_sender_init(CONFIG_SERVER_IP, CONFIG_SERVER_PORT, CONFIG_NODE_ID);

    /* Start CSI collection */
    csi_init(s_csi_queue, CONFIG_NODE_ID);

    /* Start TCP sender task */
    xTaskCreate(
        tcp_sender_task,
        "tcp_sender",
        8192,
        &s_csi_queue,
        5,
        NULL
    );

    ESP_LOGI(TAG, "CSI collection and transmission started.");
}

#include "csi_collect.h"
#include "esp_wifi.h"
#include "esp_log.h"
#include "esp_timer.h"
#include <string.h>

static const char *TAG = "CSI_COLLECT";
static int s_node_id = 0;
static QueueHandle_t s_queue = NULL;

static void wifi_csi_cb(void *ctx, wifi_csi_info_t *info)
{
    if (!info || !info->buf || !s_queue) return;

    csi_packet_t pkt = {0};
    pkt.node_id        = (uint8_t)s_node_id;
    pkt.timestamp_ms   = (uint64_t)(esp_timer_get_time() / 1000ULL);
    pkt.rssi           = (int8_t)info->rx_ctrl.rssi;

    /* Number of subcarriers: len is bytes = 2 bytes per subcarrier (real + imag int8) */
    int num_sub = info->len / 2;
    if (num_sub > MAX_SUBCARRIERS) num_sub = MAX_SUBCARRIERS;
    pkt.num_subcarriers = (uint16_t)num_sub;

    memcpy(pkt.csi_buf, info->buf, num_sub * 2);

    /* Non-blocking put — drop if queue full */
    xQueueSend(s_queue, &pkt, 0);
}

void csi_init(QueueHandle_t queue, int node_id)
{
    s_queue  = queue;
    s_node_id = node_id;

    /* Enable CSI collection */
    esp_wifi_set_csi(true);

    wifi_csi_config_t csi_cfg = {
        .lltf_en           = true,
        .htltf_en          = true,
        .stbc_htltf2_en    = true,
        .ltf_merge_en      = true,
        .channel_filter_en = false,
        .manu_scale        = false,
        .shift             = 0,
    };
    esp_wifi_set_csi_config(&csi_cfg);

    /* Register callback */
    esp_wifi_set_csi_rx_cb(wifi_csi_cb, NULL);

    ESP_LOGI(TAG, "CSI collection started. Node ID: %d, Max subcarriers: %d",
             s_node_id, MAX_SUBCARRIERS);
}

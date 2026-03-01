#include "tcp_sender.h"
#include "esp_log.h"
#include "lwip/sockets.h"
#include "lwip/netdb.h"
#include <string.h>
#include <stdint.h>

static const char *TAG = "TCP_SENDER";
static char   s_server_ip[64]  = "192.168.1.100";
static int    s_server_port     = 9000;
static int    s_node_id         = 0;
static int    s_sock            = -1;

void tcp_sender_init(const char *server_ip, int server_port, int node_id)
{
    strncpy(s_server_ip, server_ip, sizeof(s_server_ip) - 1);
    s_server_port = server_port;
    s_node_id     = node_id;
}

static int connect_to_server(void)
{
    struct sockaddr_in dest = {
        .sin_family = AF_INET,
        .sin_port   = htons(s_server_port),
    };
    inet_pton(AF_INET, s_server_ip, &dest.sin_addr);

    int sock = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (sock < 0) {
        ESP_LOGE(TAG, "Socket creation failed");
        return -1;
    }

    if (connect(sock, (struct sockaddr *)&dest, sizeof(dest)) != 0) {
        ESP_LOGE(TAG, "Connection to %s:%d failed", s_server_ip, s_server_port);
        close(sock);
        return -1;
    }

    ESP_LOGI(TAG, "Connected to %s:%d", s_server_ip, s_server_port);
    return sock;
}

/*
 * Binary packet format (little-endian):
 *   1 byte:  node_id
 *   8 bytes: timestamp_ms (uint64)
 *   1 byte:  rssi + 128  (uint8, so 0 = -128dBm, 128 = 0dBm)
 *   2 bytes: num_subcarriers (uint16)
 *   N*2 bytes: int8 real, int8 imag per subcarrier
 *
 * Total header = 12 bytes + payload
 */
static void send_packet(int sock, const csi_packet_t *pkt)
{
    uint8_t buf[12 + MAX_SUBCARRIERS * 2];
    int     pos = 0;

    buf[pos++] = pkt->node_id;

    /* timestamp_ms little-endian */
    uint64_t ts = pkt->timestamp_ms;
    for (int i = 0; i < 8; i++) {
        buf[pos++] = (uint8_t)(ts & 0xFF);
        ts >>= 8;
    }

    buf[pos++] = (uint8_t)(pkt->rssi + 128);

    uint16_t ns = pkt->num_subcarriers;
    buf[pos++] = (uint8_t)(ns & 0xFF);
    buf[pos++] = (uint8_t)(ns >> 8);

    memcpy(&buf[pos], pkt->csi_buf, ns * 2);
    pos += ns * 2;

    int sent = send(sock, buf, pos, 0);
    if (sent < 0) {
        ESP_LOGW(TAG, "Send failed — will reconnect");
        close(sock);
        s_sock = -1;
    }
}

void tcp_sender_task(void *pvParameters)
{
    QueueHandle_t *queue_ptr = (QueueHandle_t *)pvParameters;
    QueueHandle_t  queue     = *queue_ptr;

    csi_packet_t pkt;

    while (1) {
        /* Reconnect if needed */
        if (s_sock < 0) {
            s_sock = connect_to_server();
            if (s_sock < 0) {
                vTaskDelay(pdMS_TO_TICKS(3000));
                continue;
            }
        }

        /* Block up to 500ms for a packet */
        if (xQueueReceive(queue, &pkt, pdMS_TO_TICKS(500)) == pdTRUE) {
            send_packet(s_sock, &pkt);
        }
    }
}

#pragma once
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include <stdint.h>

#define MAX_SUBCARRIERS 128

typedef struct {
    uint8_t  node_id;
    uint64_t timestamp_ms;
    int8_t   rssi;
    uint16_t num_subcarriers;
    int8_t   csi_buf[MAX_SUBCARRIERS * 2];  // int8 real+imag pairs
} csi_packet_t;

void csi_init(QueueHandle_t queue, int node_id);

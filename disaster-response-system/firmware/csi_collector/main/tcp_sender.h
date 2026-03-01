#pragma once
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "csi_collect.h"

void tcp_sender_init(const char *server_ip, int server_port, int node_id);
void tcp_sender_task(void *pvParameters);  /* Pass &queue as arg */

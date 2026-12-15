#pragma once
#include "duckdb.h"
#include <stdio.h>
#include <pthread.h>

// Single-use, caller-owned until both execution and cancellation have returned.
typedef struct {
    pthread_mutex_t lock;
    duckdb_connection live;
    int cancelled;
} bli_query;
#define BLI_QUERY_INIT {PTHREAD_MUTEX_INITIALIZER, NULL, 0}
void bli_interrupt(bli_query *);
int bli_query_into(bli_query *, const char *, FILE *, FILE *, idx_t, size_t);
int bli_duckdb_query(const char *, FILE *, FILE *, idx_t);

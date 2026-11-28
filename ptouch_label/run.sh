#!/usr/bin/with-contenv bashio
# shellcheck shell=bash

export LOG_LEVEL="$(bashio::config 'log_level')"
export DRY_RUN="$(bashio::config 'dry_run')"
export PORT=8099
export DATA_DIR=/data

if bashio::config.true 'publish_sensor'; then
    export SENSOR_INTERVAL="$(bashio::config 'sensor_interval')"
else
    export SENSOR_INTERVAL=0
fi

if bashio::config.has_value 'power_switch'; then
    export POWER_SWITCH="$(bashio::config 'power_switch')"
fi
export POWER_ON_TIMEOUT="$(bashio::config 'power_on_timeout')"
export POWER_OFF_IDLE="$(bashio::config 'power_off_idle')"
export KEEP_AWAKE="$(bashio::config 'keep_awake')"

if bashio::config.true 'dry_run'; then
    bashio::log.warning "Trockenlauf aktiv: Es wird nichts gedruckt."
fi

exec python3 /app/server.py

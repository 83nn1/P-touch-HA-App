#!/usr/bin/with-contenv bashio
# shellcheck shell=bash

export LOG_LEVEL="$(bashio::config 'log_level')"
export PORT=8099

bashio::log.info "ptouch-print: $(ptouch-print --version 2>&1 | head -n1)"
bashio::log.info "Suche P-touch-Drucker …"

if ptouch-print --info; then
    bashio::log.info "Drucker gefunden."
else
    bashio::log.warning "Kein Drucker gefunden. Prüfen: USB-Kabel, Drucker eingeschaltet, Band eingelegt,"
    bashio::log.warning "Editor-Lite-Modus aus (Editor-Lite-Taste halten, bis die grüne LED erlischt)."
fi

exec python3 /app/server.py

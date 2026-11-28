# --------------------------------------------------------------------------- #
# Stage 1: ptouch-print aus dem Quellcode bauen
# --------------------------------------------------------------------------- #
# Hinweis: Seit Supervisor 2026.04 gibt es kein BUILD_FROM mehr -> FROM direkt.
# Für reproduzierbare Builds später auf einen festen Tag statt "latest" pinnen.
FROM ghcr.io/home-assistant/base:latest AS build

ARG PTOUCH_REF=v1.9

RUN apk add --no-cache \
        build-base cmake git pkgconf \
        gd-dev gettext gettext-dev libusb-dev argp-standalone \
        libpng-dev libjpeg-turbo-dev zlib-dev

RUN git clone --depth 1 --branch "${PTOUCH_REF}" \
        https://git.familie-radermacher.ch/linux/ptouch-print.git /src \
    && cmake -S /src -B /src/build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build /src/build -j"$(nproc)" \
    && install -Dm755 /src/build/ptouch-print /out/ptouch-print

# --------------------------------------------------------------------------- #
# Stage 2: Laufzeit-Image
# --------------------------------------------------------------------------- #
FROM ghcr.io/home-assistant/base:latest

RUN apk add --no-cache \
        gd libusb libintl \
        fontconfig font-dejavu \
        python3 py3-flask py3-waitress

COPY --from=build /out/ptouch-print /usr/local/bin/ptouch-print
COPY app /app
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD ["/run.sh"]

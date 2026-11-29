# Hinweis: Seit Supervisor 2026.04 gibt es kein BUILD_FROM mehr -> FROM direkt.
# Für reproduzierbare Builds später auf einen festen Tag statt "latest" pinnen.
FROM ghcr.io/home-assistant/base:latest

# libusb + pyusb: direkter USB-Zugriff auf den Drucker (kein CUPS, kein ptouch-print)
# Pillow: Rendering, Schriften: DejaVu + Liberation (metrisch kompatibel zu Arial/Times/Courier)
RUN apk add --no-cache \
        libusb \
        python3 py3-pip py3-flask py3-waitress py3-pillow py3-usb \
        font-dejavu font-liberation

COPY requirements.txt /tmp/requirements.txt
RUN pip3 install --no-cache-dir --break-system-packages -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

# HEIC/HEIF (iPhone-Fotos): optional. --no-deps, damit Pillow aus Alpine bleibt; schlägt die
# Installation fehl, werden HEIC-Bilder nur im Browser (Safari) umgewandelt.
RUN pip3 install --no-cache-dir --break-system-packages --no-deps pillow-heif==1.9.0 \
    && python3 -c "import pillow_heif" \
    || (pip3 uninstall -y --break-system-packages pillow-heif; echo "pillow-heif nicht verfügbar")

COPY app /app
COPY run.sh /run.sh
RUN chmod a+x /run.sh \
    && python3 -c "import usb.core, PIL, barcode, qrcode, flask, waitress"

WORKDIR /app
CMD ["/run.sh"]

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

COPY app /app
COPY run.sh /run.sh
RUN chmod a+x /run.sh \
    && python3 -c "import usb.core, PIL, barcode, qrcode, flask, waitress"

WORKDIR /app
CMD ["/run.sh"]

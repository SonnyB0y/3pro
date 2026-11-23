#!/usr/bin/env bash
# Sikrer Mosquitto: TLS (port 8883), login med kodeord og ACL (hvem må hvad).
# Kør på Pi'en:  sudo bash mqtt_sikring.sh [Pi-IP] [net, fx 10.178.40.0/24]
# Resultat: kodeord vises ÉN gang og gemmes i /root/mqtt_kodeord.txt (kun root kan læse).
set -euo pipefail

CERT_DIR=/etc/mosquitto/certs
CONF_DIR=/etc/mosquitto/conf.d

lav_certifikater() {            # $1 = mappe, $2 = Pi'ens IP
  local dir=$1 ip=$2
  mkdir -p "$dir"
  # 1) egen certificate authority (CA), gyldig ca. 10 år
  openssl genrsa -out "$dir/ca.key" 4096 2>/dev/null
  openssl req -x509 -new -nodes -key "$dir/ca.key" -sha256 -days 3650 \
    -subj "/CN=Sprit-station CA" -out "$dir/ca.crt"
  # 2) serverens nøgle og certifikat, med IP og localhost som gyldige navne
  openssl genrsa -out "$dir/server.key" 2048 2>/dev/null
  openssl req -new -key "$dir/server.key" -subj "/CN=$ip" -out "$dir/server.csr"
  cat > "$dir/san.ext" <<EOT
subjectAltName = IP:$ip, DNS:$ip, IP:127.0.0.1, DNS:localhost
basicConstraints = CA:FALSE
keyUsage = digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
EOT
  openssl x509 -req -in "$dir/server.csr" -CA "$dir/ca.crt" -CAkey "$dir/ca.key" \
    -CAcreateserial -out "$dir/server.crt" -days 825 -sha256 -extfile "$dir/san.ext" 2>/dev/null
  rm -f "$dir/server.csr" "$dir/san.ext"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  [[ $EUID -eq 0 ]] || { echo "Kør med sudo."; exit 1; }
  PI_IP=${1:-$(hostname -I | awk '{print $1}')}
  NET=${2:-$(echo "$PI_IP" | awk -F. '{print $1"."$2"."$3".0/24"}')}
  echo "Pi-IP: $PI_IP   Net: $NET"

  lav_certifikater "$CERT_DIR" "$PI_IP"
  chown root:mosquitto "$CERT_DIR"/*; chmod 640 "$CERT_DIR"/server.key "$CERT_DIR"/ca.key
  chmod 644 "$CERT_DIR"/ca.crt "$CERT_DIR"/server.crt

  # 3) brugere med tilfældige kodeord
  PW_PI=$(openssl rand -base64 18 | tr -d '/+=')
  PW_ESP=$(openssl rand -base64 18 | tr -d '/+=')
  : > /etc/mosquitto/passwd
  mosquitto_passwd -b /etc/mosquitto/passwd pi "$PW_PI"
  mosquitto_passwd -b /etc/mosquitto/passwd esp32 "$PW_ESP"
  chown mosquitto:mosquitto /etc/mosquitto/passwd; chmod 600 /etc/mosquitto/passwd
  umask 077
  printf 'MQTT-bruger pi:    %s\nMQTT-bruger esp32: %s\n' "$PW_PI" "$PW_ESP" > /root/mqtt_kodeord.txt

  # 4) ACL: hver enhed må kun det, den skal
  cat > /etc/mosquitto/acl <<'EOT'
user pi
topic readwrite sprit/#

user esp32
topic write sprit/level
topic read sprit/feedback
topic read sprit/kommando
EOT
  chown mosquitto:mosquitto /etc/mosquitto/acl; chmod 600 /etc/mosquitto/acl

  # 5) flyt gamle åbne indstillinger til backup, så de ikke åbner port 1883 igen
  mkdir -p /etc/mosquitto/conf.d.bak
  for f in "$CONF_DIR"/*.conf; do
    [[ -e "$f" && "$(basename "$f")" != "sikker.conf" ]] || continue
    if grep -qiE '^\s*(listener\s+1883|allow_anonymous\s+true)' "$f"; then
      mv "$f" /etc/mosquitto/conf.d.bak/ && echo "Flyttet åben konfiguration: $f"
    fi
  done
  if grep -qiE '^\s*(listener\s+1883|allow_anonymous\s+true)' /etc/mosquitto/mosquitto.conf; then
    echo "ADVARSEL: /etc/mosquitto/mosquitto.conf indeholder åbne indstillinger (listener 1883 / allow_anonymous true). Fjern dem."
  fi

  cat > "$CONF_DIR/sikker.conf" <<EOT
listener 8883
cafile $CERT_DIR/ca.crt
certfile $CERT_DIR/server.crt
keyfile $CERT_DIR/server.key
tls_version tlsv1.2
allow_anonymous false
password_file /etc/mosquitto/passwd
acl_file /etc/mosquitto/acl
EOT

  # 6) firewall: kun krypteret port fra eget net
  if command -v ufw >/dev/null; then
    ufw delete allow from "$NET" to any port 1883 proto tcp >/dev/null 2>&1 || true
    ufw allow from "$NET" to any port 8883 proto tcp
  fi

  # 7) ca_crt.h til ESP32-koden
  { echo 'const char* CA_CERT = R"EOF('; cat "$CERT_DIR/ca.crt"; echo ')EOF";'; } > ./ca_crt.h

  systemctl restart mosquitto
  sleep 1
  systemctl is-active --quiet mosquitto && echo "Mosquitto kører." || { echo "Mosquitto startede ikke: journalctl -u mosquitto -n 30"; exit 1; }
  echo
  echo "Kodeord er gemt i /root/mqtt_kodeord.txt (sudo cat /root/mqtt_kodeord.txt)"
  echo "Filen ca_crt.h er lavet i $(pwd) – læg den i ESP32-sketchens mappe."
  echo
  echo "Test:  mosquitto_pub -h localhost -p 8883 --cafile $CERT_DIR/ca.crt -u pi -P '<kodeord>' -t sprit/test -m hej"
fi
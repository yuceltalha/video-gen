FROM node:24.14.0-bookworm-slim@sha256:d8e448a56fc63242f70026718378bd4b00f8c82e78d20eefb199224a4d8e33d8

ARG CHROMIUM_VERSION=156.0.8078.114-1~deb12u1
ARG FFMPEG_VERSION=7:5.1.9-0+deb12u1
RUN apt-get -o Acquire::Retries=3 update && apt-get install -y --no-install-recommends \
    ca-certificates "chromium=${CHROMIUM_VERSION}" "ffmpeg=${FFMPEG_VERSION}" fonts-dejavu-core=2.37-6 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/hyperframes
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY run.sh /opt/hyperframes/run.sh
ENV PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium \
    HYPERFRAMES_BROWSER_PATH=/usr/bin/chromium \
    HOME=/tmp \
    XDG_CACHE_HOME=/tmp/cache \
    HYPERFRAMES_NO_TELEMETRY=1 \
    NO_COLOR=1
USER node
ENTRYPOINT ["/bin/sh", "/opt/hyperframes/run.sh"]

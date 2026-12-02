#!/bin/sh
set -eu
mkdir -p /tmp/project
cp -R /input/. /tmp/project/
cp /opt/hyperframes/node_modules/gsap/dist/gsap.min.js /tmp/project/gsap.js
cd /tmp/project
exec /opt/hyperframes/node_modules/.bin/hyperframes "$@"

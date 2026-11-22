# syntax=docker/dockerfile:1.7
# Dashboard (React + Vite). The bundle is built with Node, then served by nginx on
# port 5173; nginx forwards /api/ to the `backend` service on port 8000.
#   docker build -f docker/frontend.Dockerfile -t khdl-g9/frontend .
FROM node:22-alpine AS build

WORKDIR /app

# Copy the manifests first so `npm ci` is cached until dependencies change.
COPY frontend-react/package.json frontend-react/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend-react/ ./
# VITE_TEAM7_API_URL is intentionally left unset: the bundle calls /api/v1, the
# same origin nginx proxies below. Set it only when the API is served elsewhere.
RUN npm run build

FROM nginx:1.27-alpine AS runtime

COPY docker/frontend.nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 5173
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -qO- http://127.0.0.1:5173/ >/dev/null 2>&1 || exit 1

CMD ["nginx", "-g", "daemon off;"]

FROM node:26-alpine AS build
WORKDIR /app
ARG VITE_API_BASE_URL=/api/v1
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
COPY frontend/package*.json ./
RUN npm ci
COPY frontend .
RUN npm run build && mv dist/.vite/browser-policy.conf /tmp/openzev-browser-policy.conf

FROM nginx:1.31-alpine
ARG OCI_TITLE="openZEV Frontend"
ARG OCI_DESCRIPTION="openZEV frontend web application"
ARG OCI_URL="https://github.com/splattner/openzev"
ARG OCI_SOURCE="https://github.com/splattner/openzev"
ARG OCI_VENDOR="openZEV"
ARG OCI_LICENSES="AGPL-3.0"
ARG OCI_AUTHORS="openZEV Contributors"
ARG OCI_VERSION="dev"
ARG OCI_REVISION="unknown"
ARG OCI_CREATED="unknown"

LABEL org.opencontainers.image.title="$OCI_TITLE" \
    org.opencontainers.image.description="$OCI_DESCRIPTION" \
    org.opencontainers.image.url="$OCI_URL" \
    org.opencontainers.image.source="$OCI_SOURCE" \
    org.opencontainers.image.vendor="$OCI_VENDOR" \
    org.opencontainers.image.licenses="$OCI_LICENSES" \
    org.opencontainers.image.authors="$OCI_AUTHORS" \
    org.opencontainers.image.version="$OCI_VERSION" \
    org.opencontainers.image.revision="$OCI_REVISION" \
    org.opencontainers.image.created="$OCI_CREATED"

# compose overrides this with nginx.compose.conf to proxy /api same-origin.
ARG NGINX_CONF=nginx.conf
COPY docker/nginx-logging.conf /etc/nginx/openzev-logging.conf
COPY docker/nginx-assets.conf /etc/nginx/openzev-assets.conf
COPY docker/nginx-browser-headers.conf /etc/nginx/openzev-browser-headers.conf
COPY --from=build /tmp/openzev-browser-policy.conf /etc/nginx/openzev-browser-policy.conf
COPY frontend/$NGINX_CONF /etc/nginx/conf.d/default.conf
# The base image's entrypoint fills in the DNS server from /etc/resolv.conf.
# Only nginx.compose.conf includes the result.
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 NGINX_ENVSUBST_OUTPUT_DIR=/tmp
COPY frontend/nginx.resolver.conf.template /etc/nginx/templates/resolver.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
# Run unprivileged: use a /tmp PID and writable nginx runtime directories.
RUN sed -i '/^user[[:space:]]/d' /etc/nginx/nginx.conf \
    && sed -i 's#^pid[[:space:]].*#pid /tmp/nginx.pid;#' /etc/nginx/nginx.conf \
    && sed -i -e 's#^\(\s*\)error_log[[:space:]].*#\1error_log /dev/stderr warn;#' /etc/nginx/nginx.conf \
    && chown -R 10001:10001 /var/cache/nginx /var/log/nginx
USER 10001:10001
EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]

# Multi-stage build: compile with Node, serve static assets with nginx.
FROM node:22-alpine AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM nginx:1.27-alpine AS runtime
COPY --from=build /app/dist /usr/share/nginx/html
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
# Drop root. nginx:alpine already defines the `nginx` user.
# Expose the non-privileged port we configure in nginx.conf.
EXPOSE 8080

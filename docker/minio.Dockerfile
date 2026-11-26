# syntax=docker/dockerfile:1.7
# MinIO server, built from the pinned upstream source tag.
#
# Upstream stopped publishing container images: since the 2025-10 security
# release the project is "source-only distribution", and the Docker Hub
# repositories `minio/minio` and `minio/mc` return 404. The old plan of pulling
# the official image therefore cannot work on a clean machine; this file builds
# the server from the upstream tag instead, which keeps the provenance official
# and the version pinned.
#
# Licence: MinIO is AGPL-3.0. It only listens on loopback here and the binary is
# never shipped, so the licence adds no obligation of its own; bumping the tag is
# an ordinary dependency bump.
#
#   docker build -f docker/minio.Dockerfile -t khdl-g9/minio .
#
# Bump MINIO_TAG and MINIO_COMMIT together. The build checks that the tag still
# points at the pinned commit, so a moved or re-pushed tag fails the build
# instead of silently changing the server.
FROM golang:1.24-alpine AS build

ARG MINIO_TAG=RELEASE.2025-10-15T17-29-55Z
ARG MINIO_COMMIT=9e49d5e7a648f00e26f2246f4dc28e6b07f8c84a

RUN apk add --no-cache git make bash

WORKDIR /src
RUN git clone --quiet --depth 1 --branch "${MINIO_TAG}" \
        https://github.com/minio/minio .
RUN test "$(git rev-parse HEAD)" = "${MINIO_COMMIT}" || \
    { echo "tag ${MINIO_TAG} no longer points at ${MINIO_COMMIT}" >&2; exit 1; }

# Same flags as the upstream Makefile's `build` target. `gen-ldflags.go` reads the
# tag checkout above, so it only runs after the clone; MINIO_RELEASE=RELEASE makes
# `minio --version` report the release tag rather than "DEVELOPMENT...".
RUN LDFLAGS="$(MINIO_RELEASE=RELEASE go run buildscripts/gen-ldflags.go)" && \
    CGO_ENABLED=0 go build -tags kqueue -trimpath --ldflags "${LDFLAGS}" -o /out/minio .

# curl stays in the runtime image for the Compose health check; the server itself
# is a static Go binary. Runs as root like the previous image so the named
# `minio_data` volume keeps working whoever created it.
FROM alpine:3.22

RUN apk add --no-cache ca-certificates curl

COPY --from=build /out/minio /usr/bin/minio

VOLUME ["/data"]
EXPOSE 9000 9001

ENTRYPOINT ["minio"]

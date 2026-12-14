# ---- build stage ----
FROM golang:1.27 AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY *.go ./
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/payments-svc .

# ---- runtime stage ----
FROM alpine:3.25
RUN apk upgrade --no-cache \
    && adduser -D -u 10001 app
COPY --from=build /out/payments-svc /usr/local/bin/payments-svc
USER 10001
EXPOSE 8081
ENTRYPOINT ["payments-svc"]

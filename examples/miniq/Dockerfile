FROM golang:1.27-alpine AS build
WORKDIR /src
COPY go.mod *.go ./
RUN CGO_ENABLED=0 go build -o /miniq .

FROM alpine:3.22
COPY --from=build /miniq /usr/local/bin/miniq

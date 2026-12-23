FROM golang:1.27-alpine AS build
WORKDIR /src
COPY go.mod main.go ./
RUN CGO_ENABLED=0 go build -trimpath -o /api .

FROM scratch
COPY --from=build /api /api
CMD ["/api"]

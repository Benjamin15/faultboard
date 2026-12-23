FROM rust:1-slim AS build
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY src ./src
RUN cargo build --release --locked

FROM debian:13-slim
COPY --from=build /src/target/release/api /usr/local/bin/api
CMD ["api"]

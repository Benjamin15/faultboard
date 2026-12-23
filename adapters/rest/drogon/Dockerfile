FROM debian:13-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates cmake g++ git libjsoncpp-dev libssl-dev make uuid-dev zlib1g-dev
RUN git clone --depth 1 --branch v1.9.14 --recurse-submodules https://github.com/drogonframework/drogon /drogon \
    && cmake -S /drogon -B /drogon/build -DCMAKE_BUILD_TYPE=Release -DBUILD_ORM=OFF -DBUILD_CTL=OFF \
        -DBUILD_EXAMPLES=OFF -DBUILD_BROTLI=OFF -DBUILD_YAML_CONFIG=OFF \
    && cmake --build /drogon/build --target install --parallel "$(nproc)"
WORKDIR /src
COPY CMakeLists.txt main.cc ./
RUN cmake -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build

FROM debian:13-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    libjsoncpp26 libssl3t64 libuuid1 zlib1g && rm -rf /var/lib/apt/lists/*
COPY --from=build /src/build/api /usr/local/bin/api
CMD ["api"]

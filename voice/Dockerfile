FROM rust:1-bookworm AS build
ARG REV=c2e03f26442ab2e4b9e14c3919a85eede2f86d84
WORKDIR /src
RUN git init && git remote add origin https://github.com/dkaraush/tinyasr.git && \
    git fetch --depth=1 --filter=blob:none origin "$REV" && \
    git checkout FETCH_HEAD -- src Cargo.toml LICENSE models/fr-de.tzf.gz models/silero_vad.onnx.gz && \
    gzip -d models/*.gz && cargo rustc --release --lib --features c-api --crate-type cdylib

ARG BASE=https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/fr_FR-siwis-medium
RUN curl -fsSL --retry 3 "$BASE.onnx" -o siwis.onnx && \
    curl -fsSL --retry 3 "$BASE.onnx.json" -o siwis.onnx.json && \
    echo "b1d946fd68d0347155fa59bce0a018924abbef3c1561181db45ca463d83963ef  siwis.onnx" | sha256sum -c - && \
    echo "3b3efdbcdcae930c40d8255527170ec5c87bf05e510b67f53d75fd028df40f43  siwis.onnx.json" | sha256sum -c -

FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libstdc++6 && rm -rf /var/lib/apt/lists/* && \
    pip install --no-cache-dir piper-tts==1.3.0 onnxruntime==1.32.0
WORKDIR /line
COPY --from=build /src/target/release/libtinyasr.so /src/models/* /src/siwis.onnx* /src/LICENSE ./
COPY *.py ./
USER 65534
ENV PYTHONDONTWRITEBYTECODE=1
RUN --network=none python -m unittest && python smoke.py
CMD ["python", "server.py"]

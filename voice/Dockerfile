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
RUN git checkout FETCH_HEAD -- models/en-ru-uk.tzf.gz && gzip -d models/en-ru-uk.tzf.gz
ARG EN=https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium
RUN curl -fsSL --retry 3 "$EN.onnx" -o en.onnx && \
    curl -fsSL --retry 3 "$EN.onnx.json" -o en.onnx.json && \
    echo "5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f  en.onnx" | sha256sum -c - && \
    echo "efe19c417bed055f2d69908248c6ba650fa135bc868b0e6abb3da181dab690a0  en.onnx.json" | sha256sum -c -
RUN for pair in fr_en en_fr; do curl -fsSL --retry 3 "https://argos-net.com/v1/translate-${pair}-1_9.argosmodel" -o "$pair.zip" || exit 1; done && \
    echo "3a65ed83364f4e7b06e30f9dd823db1934899ed3ce839e63f46dc7b09dc797b4  en_fr.zip" | sha256sum -c - && \
    echo "3b3052fee6bb1e8e8e632a26a723eb2a2c7710dfe73ba61ffd9b83e85d4f14c1  fr_en.zip" | sha256sum -c -

FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libstdc++6 && rm -rf /var/lib/apt/lists/* && \
    pip install --no-cache-dir piper-tts==1.3.0 onnxruntime==1.32.0
WORKDIR /line
COPY --from=build /src/target/release/libtinyasr.so /src/models/* /src/siwis.onnx* /src/LICENSE ./
COPY --from=build /src/en.onnx* /src/*.zip ./
RUN pip install --no-cache-dir ctranslate2==4.6.0 sentencepiece==0.2.1 && \
    for zip in *.zip; do python -m zipfile -e "$zip" . || exit 1; done && rm *.zip
COPY *.py ./
USER 65534
ENV PYTHONDONTWRITEBYTECODE=1
RUN --network=none python -m unittest && python smoke.py
CMD ["python", "server.py"]

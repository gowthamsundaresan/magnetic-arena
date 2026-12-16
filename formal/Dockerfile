FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates curl zstd && rm -rf /var/lib/apt/lists/*
ENV PATH="/opt/lean/bin:${PATH}" LEAN_NUM_THREADS=2
RUN curl -fsSL --retry 3 https://github.com/leanprover/lean4/releases/download/v4.37.0/lean-4.37.0-linux.tar.zst -o /tmp/lean.tar.zst && \
    echo '7b808df6098591a7f3ce1d473e7a6d55043683fc9fb35242db744ce871f25a43  /tmp/lean.tar.zst' | sha256sum -c - && \
    mkdir /opt/lean && tar --zstd -xf /tmp/lean.tar.zst --strip-components=1 -C /opt/lean && rm /tmp/lean.tar.zst
WORKDIR /opt/mathlib
RUN git clone --depth=1 --branch v4.37.0 https://github.com/leanprover-community/mathlib4.git . && \
    test "$(git rev-parse HEAD)" = b19a33db3379b26e9dd8e640ee93c4f0548fca0a && \
    lake exe cache get Mathlib/Analysis/SpecialFunctions/Trigonometric/Basic.lean Mathlib/MeasureTheory/Integral/IntervalIntegral/Basic.lean Mathlib/Tactic/NormNum.lean Mathlib/Tactic/Linarith.lean Mathlib/Tactic/Positivity.lean && \
    lake env printenv LEAN_PATH > /opt/lean-path && chmod -R a+rX /opt/mathlib && rm -rf /root/.cache
WORKDIR /work
USER 65534:65534

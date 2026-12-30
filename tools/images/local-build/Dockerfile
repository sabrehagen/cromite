# Lean local Cromite build image for Android/Linux builds.
#
# Upstream uazo/cromite-build stopped publishing tags to Docker Hub after
# v147, whereas uazo/chromium:<VERSION> continues to publish for every
# Chromium release (including 153.0.8010.37). This Dockerfile layers only
# what Android/Linux builds need on top of uazo/chromium:<VERSION>, skipping
# Windows toolchains, Kythe, clangd-indexer, and Goma.

ARG VERSION
FROM uazo/chromium:${VERSION}

USER lg
WORKDIR /home/lg/working_dir

# Clear any proxy configuration baked into uazo's upstream base image.
ENV HTTP_PROXY="" \
    HTTPS_PROXY="" \
    http_proxy="" \
    https_proxy="" \
    NO_PROXY="" \
    no_proxy="" \
    CIPD_CACHE_DIR=/home/lg/working_dir/.cipd_cache \
    VPYTHON_VIRTUALENV_ROOT=/home/lg/vpython_root

RUN sudo rm -f /etc/apt/apt.conf.d/*proxy* /etc/apt/apt.conf.d/01proxy && \
    printf 'Acquire::http::Proxy "DIRECT";\nAcquire::https::Proxy "DIRECT";\n' \
      | sudo tee /etc/apt/apt.conf.d/99no-proxy >/dev/null && \
    sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq && \
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
      ccache \
      golang-go \
      libgoogle-glog-dev \
      libgrpc++1 \
      lsof \
      nano \
      parallel \
      patchutils \
      python3-pil \
      sed && \
    sudo rm -rf /var/lib/apt/lists/*

# Flatten Chromium git subrepos so Cromite patches touching v8, skia,
# devtools-frontend, perfetto, or boringssl apply in a single git tree,
# matching tools/images/cromite-source/apply-cromite-patches.sh.
RUN set -euo pipefail; \
    cd /home/lg/working_dir/chromium/src; \
    for sub in \
      v8 \
      third_party/devtools-frontend \
      third_party/skia \
      third_party/perfetto \
      third_party/boringssl/src; do \
      [ -d "$sub" ] || continue; \
      rm -rf "$sub/.git" "$sub/src/.git"; \
      cp -a "$sub" "${sub}-bis"; \
      git rm -rf --quiet "$sub" || true; \
      git submodule deinit -f "$sub" 2>/dev/null || true; \
      rm -rf "$sub"; \
      mv "${sub}-bis" "$sub"; \
      git add -f "$sub" >/dev/null; \
      git commit -q -m ":NOEXPORT: flatten $sub"; \
    done; \
    git tag -f cromite-base; \
    git prune

# Build uazo/mtool used by Cromite's build scripts.
RUN git clone --depth 1 https://github.com/uazo/mtool /home/lg/working_dir/mtool && \
    make -C /home/lg/working_dir/mtool

# Prepare vpython3 environments, devtools-frontend rollup libs, PGO/AFDO
# profiles (required by chrome_pgo_phase = 2 in build/cromite.gn_args), and
# Linux clang prebuild.
RUN set -euo pipefail; \
    export WORKSPACE=/home/lg/working_dir; \
    export PATH="$WORKSPACE/chromium/src/third_party/llvm-build/Release+Asserts/bin:$WORKSPACE/depot_tools:/usr/local/go/bin:$WORKSPACE/mtool/bin:$PATH"; \
    mkdir -p "$CIPD_CACHE_DIR" "$VPYTHON_VIRTUALENV_ROOT" /home/lg/working_dir/cromite; \
    echo ../../../../../usr/bin > "$WORKSPACE/depot_tools/python3_bin_reldir.txt"; \
    cd "$WORKSPACE/chromium/src"; \
    for spec in \
      .vpython3 \
      ../../depot_tools/.vpython3 \
      third_party/angle/.vpython3 \
      third_party/catapult/.vpython3 \
      third_party/webrtc/.vpython3 \
      v8/.vpython3 \
      v8/tools/.vpython3 \
      tools/flags/.vpython3 \
      third_party/dawn/.vpython3; do \
      [ -f "$spec" ] && vpython3 -vpython-spec "$spec" -vpython-root "$VPYTHON_VIRTUALENV_ROOT" -vpython-tool install; \
    done; \
    (cd third_party/devtools-frontend/src && vpython3 scripts/deps/sync_rollup_libs.py); \
    for pgo_target in android-desktop-arm64 android-desktop-x64 android-arm32 linux; do \
      python3 tools/update_pgo_profiles.py --target="$pgo_target" update --gs-url-base=chromium-optimization-profiles/pgo_profiles; \
    done; \
    python3 v8/tools/builtins-pgo/download_profiles.py download --depot-tools third_party/depot_tools --check-v8-revision; \
    python3 tools/download_optimization_profile.py \
      --newest_state=chrome/android/profiles/newest.txt \
      --local_state=chrome/android/profiles/local.txt \
      --output_name=chrome/android/profiles/afdo.prof \
      --gs_url_base=chromeos-prebuilt/afdo-job/llvm; \
    python3 tools/download_optimization_profile.py \
      --newest_state=chrome/android/profiles/arm.newest.txt \
      --local_state=chrome/android/profiles/arm.local.txt \
      --output_name=chrome/android/profiles/arm.afdo.prof \
      --gs_url_base=chromeos-prebuilt/afdo-job/llvm; \
    python3 tools/clang/scripts/update.py --package=clang --host-os=linux --no-clear=true

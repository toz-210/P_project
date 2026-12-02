FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive
ENV SUBJECTS_DIR=/subjects
ENV HYLLFUZZ_DIR=/hyllfuzz

RUN apt-get update && apt-get install -y \
    build-essential \
    wget \
    curl \
    git \
    autoconf \
    libtool \
    pkg-config \
    cmake \
    zlib1g-dev \
    libssl-dev \
    libreadline-dev \
    python3 \
    python3-pip \
    ca-certificates \
    liblzma-dev \
    libicu-dev \
    bison \
    flex \
    texinfo \
    libedit-dev \
    gcovr \
    clang-12 \
    clang++-12 \
    llvm-12-dev \
    llvm-12 \
    clang-14 \
    llvm-14-dev \
    llvm-14 \
    lld-14 \
    xxd \
    unzip \
    automake \
    && apt-get clean

RUN ln -sf /usr/bin/clang-12 /usr/bin/clang
RUN ln -sf /usr/bin/clang++-12 /usr/bin/clang++
ENV LLVM_CONFIG=/usr/bin/llvm-config-12

# Create directory structure
RUN mkdir -p /subjects

# Fetch jq source
WORKDIR /subjects
RUN git clone https://github.com/jqlang/jq.git && \
    cd jq && git checkout a8f27cc && \
    git submodule update --init && \
    cd .. && \
    cp -r jq jq-ori && \
    cp -r jq jq-gcovr

# Build AFL 2.57b (original HyLLfuzz base; auxiliary experiment only)
ARG HYLLFUZZ_HOST_DIR 
COPY ${HYLLFUZZ_HOST_DIR} /hyllfuzz
RUN cd /hyllfuzz/ && make && cd llvm_mode && make && cd .. && make install

# Build AFL++ (base fuzzer of every experiment group; needs LLVM >= 14)
RUN cd /hyllfuzz/aflpp && LLVM_CONFIG=llvm-config-14 CC=clang-14 CXX=clang++-14 ./build.sh
ENV AFLPP_DIR=/hyllfuzz/aflpp/AFLplusplus

# Build e9patch/tool
WORKDIR /hyllfuzz/agent/AutoBug
RUN git clean -d -f
RUN bash -x build.sh

WORKDIR ${SUBJECTS_DIR}/jq
RUN mkdir -p ${SUBJECTS_DIR}/bins/afl && \
    autoreconf -fi && \
    CC=${HYLLFUZZ_DIR}/afl-clang-fast \
    CXX=${HYLLFUZZ_DIR}/afl-clang-fast++ \
    ./configure --disable-shared --disable-maintainer-mode && \
    make -j$(nproc) && \
    cp jq ${SUBJECTS_DIR}/bins/afl/

# Build jq with AFL++ instrumentation, then the CmpLog build (AFL_LLVM_CMPLOG=1)
RUN cp -r ${SUBJECTS_DIR}/jq-ori ${SUBJECTS_DIR}/jq-aflpp && \
    cp -r ${SUBJECTS_DIR}/jq-ori ${SUBJECTS_DIR}/jq-cmplog
WORKDIR ${SUBJECTS_DIR}/jq-aflpp
RUN mkdir -p ${SUBJECTS_DIR}/bins/aflpp && \
    autoreconf -fi && \
    CC=${AFLPP_DIR}/afl-clang-fast CXX=${AFLPP_DIR}/afl-clang-fast++ \
    ./configure --disable-shared --disable-maintainer-mode && \
    make -j$(nproc) && \
    cp jq ${SUBJECTS_DIR}/bins/aflpp/
WORKDIR ${SUBJECTS_DIR}/jq-cmplog
RUN mkdir -p ${SUBJECTS_DIR}/bins/cmplog && \
    autoreconf -fi && \
    AFL_LLVM_CMPLOG=1 CC=${AFLPP_DIR}/afl-clang-fast CXX=${AFLPP_DIR}/afl-clang-fast++ \
    ./configure --disable-shared --disable-maintainer-mode && \
    AFL_LLVM_CMPLOG=1 make -j$(nproc) && \
    cp jq ${SUBJECTS_DIR}/bins/cmplog/

# Build jq with gcovr instrumentation
WORKDIR ${SUBJECTS_DIR}/jq-gcovr
RUN mkdir -p ${SUBJECTS_DIR}/bins/gcovr && \
    autoreconf -fi && \
    CC="gcc -fprofile-arcs -ftest-coverage" \
    CXX="g++ -fprofile-arcs -ftest-coverage" \
    ./configure --disable-shared --disable-maintainer-mode && \
    make -j$(nproc) && \
    cp jq ${SUBJECTS_DIR}/bins/gcovr/

# Build jq for AutoTrace
WORKDIR ${SUBJECTS_DIR}/jq-ori
RUN autoreconf -fi && \
    CFLAGS="-O0 -g" CXXFLAGS="-O0 -g" \
    ./configure --disable-shared --disable-maintainer-mode && \
    make -j$(nproc) && \
    cd ${HYLLFUZZ_DIR}/agent/AutoBug && \
    ./AutoTrace instrument ${SUBJECTS_DIR}/jq-ori/jq

# Setup fuzzing environment
WORKDIR /fuzzing
RUN mkdir -p ./input ./output
COPY ./shared/seeds/jq/14.json /fuzzing/input/
COPY ./shared/run_fuzzer.sh .
RUN pip install openai

CMD ['/bin/bash']

// Standalone native transfer diagnostic; no runtime configuration changes.
// CUDA 13, sm_89. Compare identical contiguous transfers enqueued directly
// and as a captured graph. CPU submission is not the GPU copy duration.
#include <cuda_runtime.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>

using Clock = std::chrono::steady_clock;
constexpr size_t MiB = 1u << 20;
void check(cudaError_t code, const char* expr) {
    if (code != cudaSuccess)
        throw std::runtime_error(std::string(expr) + ": " + cudaGetErrorString(code));
}
#define CK(x) check((x), #x)
struct Sample { double submit_us, event_us, wall_us; };
double us(Clock::duration d) {
    return std::chrono::duration<double,std::micro>(d).count();
}
double median(std::vector<double> v) {
    std::sort(v.begin(),v.end());
    return v.size()%2 ? v[v.size()/2] : (v[v.size()/2-1]+v[v.size()/2])*.5;
}
void report(size_t bytes, unsigned ops, const char* path, const std::vector<Sample>& s) {
    std::vector<double> cpu,gpu,wall;
    for (auto v:s) { cpu.push_back(v.submit_us);gpu.push_back(v.event_us);wall.push_back(v.wall_us); }
    std::printf("%zu,%u,%zu,%s,%zu,%.4f,%.4f,%.4f,%.4f,%.4f\n",bytes,ops,bytes/ops,path,s.size(),
        median(cpu),median(gpu),median(wall),*std::min_element(gpu.begin(),gpu.end()),
        *std::max_element(gpu.begin(),gpu.end()));
    std::fflush(stdout);
}
int main() try {
    cudaDeviceProp prop{};
    CK(cudaGetDeviceProperties(&prop,0));
    if (prop.major!=8 || prop.minor!=9) throw std::runtime_error("SM89 required");
    CK(cudaSetDevice(0));
    cudaStream_t stream{};
    CK(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
    cudaEvent_t begin{}, end{};
    CK(cudaEventCreate(&begin)); CK(cudaEventCreate(&end));
    unsigned char *src=nullptr,*dst=nullptr;
    CK(cudaMalloc(&src,64*MiB)); CK(cudaMalloc(&dst,64*MiB));
    std::vector<unsigned char> expected(64*MiB), actual(64*MiB);
    uint32_t rng=0x9e3779b9u;
    for (auto& b:expected) {
        rng ^= rng<<13; rng ^= rng>>17; rng ^= rng<<5;
        b=static_cast<unsigned char>(rng);
    }
    CK(cudaMemcpy(src,expected.data(),expected.size(),cudaMemcpyHostToDevice));
    std::puts("bytes,operations,operation_bytes,path,samples,cpu_submit_us,event_us,wall_us,event_min_us,event_max_us");
    for (size_t mib:{1,4,8,32,64}) {
        for (unsigned ops:{1,2,4,8,16,64,256}) {
            const size_t bytes=mib*MiB, stride=bytes/ops;
            auto submit=[&] {
                for (unsigned i=0;i<ops;++i)
                    CK(cudaMemcpyAsync(dst+i*stride,src+i*stride,stride,cudaMemcpyDeviceToDevice,stream));
            };
            cudaGraph_t graph{};
            cudaGraphExec_t executable{};
            CK(cudaStreamBeginCapture(stream,cudaStreamCaptureModeThreadLocal));
            submit();
            CK(cudaStreamEndCapture(stream,&graph));
            CK(cudaGraphInstantiate(&executable,graph,0));
            size_t nodes=0;
            CK(cudaGraphGetNodes(graph,nullptr,&nodes));
            if (nodes!=ops) throw std::runtime_error("unexpected captured copy count");
            auto measure=[&](bool use_graph) {
                CK(cudaEventRecord(begin,stream));
                auto t0=Clock::now();
                if (use_graph) CK(cudaGraphLaunch(executable,stream)); else submit();
                auto t1=Clock::now();
                CK(cudaEventRecord(end,stream));
                CK(cudaEventSynchronize(end));
                auto t2=Clock::now();
                float ms=0;
                CK(cudaEventElapsedTime(&ms,begin,end));
                return Sample{us(t1-t0),double(ms)*1000,us(t2-t0)};
            };
            for (int warm=0;warm<5;++warm) { measure(false);measure(true); }
            std::array<std::vector<Sample>,2> samples;
            for (int rep=0;rep<21;++rep)
                for (int i=0;i<2;++i) {
                    const int path=(rep+i)%2;
                    samples[path].push_back(measure(path!=0));
                }
            // Validate each path independently after erasing the destination.
            for (int path=0;path<2;++path) {
                CK(cudaMemsetAsync(dst,0,bytes,stream));
                measure(path!=0);
                CK(cudaMemcpy(actual.data(),dst,bytes,cudaMemcpyDeviceToHost));
                if (std::memcmp(expected.data(),actual.data(),bytes)!=0)
                    throw std::runtime_error("copy verification failed");
                report(bytes,ops,path?"graph":"direct",samples[path]);
            }
            CK(cudaGraphExecDestroy(executable)); CK(cudaGraphDestroy(graph));
        }
    }
    CK(cudaFree(dst));CK(cudaFree(src));
    CK(cudaEventDestroy(begin));CK(cudaEventDestroy(end));CK(cudaStreamDestroy(stream));
    std::fprintf(stderr,"PASS: 70 path/shape byte comparisons\n");
    return 0;
} catch(const std::exception& e) {
    std::fprintf(stderr,"FAIL: %s\n",e.what());return 1;
}

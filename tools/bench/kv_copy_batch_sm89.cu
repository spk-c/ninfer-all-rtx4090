// Experimental single-device, non-residue KV page copy screen.
// Dynamic page indices, real page-major and head-major addressing patterns.
// No production runtime dependency; compile with CUDA 13.4, sm_89.
#include <cuda_runtime.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>

constexpr unsigned MaxPlanes=64, MaxPairs=16, PageCount=128;
using Clock=std::chrono::steady_clock;
void check(cudaError_t code,const char* expr) {
    if(code!=cudaSuccess) throw std::runtime_error(std::string(expr)+": "+cudaGetErrorString(code));
}
#define CK(x) check((x),#x)
struct Plane {
    uint64_t base, row_bytes, page_pitch, head_pitch;
    unsigned heads;
};
struct Pair { unsigned src,dst; };
struct Work {
    unsigned planes,pairs;
    Plane plane[MaxPlanes];
    Pair pair[MaxPairs];
};
// Independent copies only: repeated sources allowed, destinations unique and
// disjoint from all sources. Self-copy is rejected by this prototype.
bool independent(const Work& w) {
    if(!w.planes || w.planes>MaxPlanes || !w.pairs || w.pairs>MaxPairs) return false;
    for(unsigned i=0;i<w.pairs;++i) {
        if(w.pair[i].src>=PageCount || w.pair[i].dst>=PageCount) return false;
        for(unsigned j=0;j<w.pairs;++j) {
            if(w.pair[i].dst==w.pair[j].src ||
               (i!=j && w.pair[i].dst==w.pair[j].dst)) return false;
        }
    }
    return true;
}
__global__ void copy_kernel(unsigned char* base, const __grid_constant__ Work work) {
    const unsigned pair=blockIdx.x/work.planes, plane=blockIdx.x%work.planes;
    const Plane p=work.plane[plane];
    const unsigned head=blockIdx.y;
    if(head>=p.heads) return;
    const Pair q=work.pair[pair];
    const uint64_t offset=p.base+head*p.head_pitch;
    const auto* src=reinterpret_cast<const uint4*>(base+offset+q.src*p.page_pitch);
    auto* dst=reinterpret_cast<uint4*>(base+offset+q.dst*p.page_pitch);
    for(uint64_t i=threadIdx.x;i<p.row_bytes/sizeof(uint4);i+=blockDim.x)
        dst[i]=src[i];
}
struct Geometry { const char* name; unsigned planes,heads,row; bool head_major; };
Work geometry_work(Geometry g,unsigned count,size_t& bytes) {
    Work w{}; w.planes=g.planes;w.pairs=count;
    bytes=0;
    for(unsigned i=0;i<g.planes;++i) {
        // Nonuniform row widths for mixed KV/scales; padded 256-byte pitch.
        unsigned row=(g.row==0 ? (i%4==0 ? 256u : i%4==1 ? 4096u : 16384u) : g.row);
        uint64_t page_pitch=(g.head_major?row:row*g.heads)+256;
        uint64_t head_pitch=g.head_major?page_pitch*PageCount:row;
        w.plane[i]={bytes,row,page_pitch,head_pitch,g.heads};
        bytes+=g.head_major?head_pitch*g.heads:page_pitch*PageCount;
        bytes+=256; // guard between planes
    }
    return w;
}
void select(Work& w,unsigned variant) {
    // All destinations live in the upper half, but change every iteration;
    // sources include repeated references in the final variant.
    for(unsigned i=0;i<w.pairs;++i)
        w.pair[i]={(variant%5==4 ? i%2 : (i*3+variant*7)%64),
                   64+(i*5+variant*11)%64};
    if(!independent(w)) throw std::runtime_error("invalid independent page set");
}
void original(unsigned char* base,const Work& w,Geometry g,cudaStream_t stream) {
    for(unsigned i=0;i<w.pairs;++i)
        for(unsigned j=0;j<w.planes;++j) {
            const Plane& p=w.plane[j];const Pair& q=w.pair[i];
            auto* dst=base+p.base+q.dst*p.page_pitch;
            const auto* src=base+p.base+q.src*p.page_pitch;
            if(g.head_major)
                CK(cudaMemcpy2DAsync(dst,p.head_pitch,src,p.head_pitch,p.row_bytes,p.heads,
                                     cudaMemcpyDeviceToDevice,stream));
            else
                CK(cudaMemcpyAsync(dst,src,p.row_bytes*p.heads,cudaMemcpyDeviceToDevice,stream));
        }
}
void native_batch(unsigned char* base,const Work& w,Geometry g,cudaStream_t stream) {
    std::vector<void*> dsts;
    std::vector<const void*> srcs;
    std::vector<size_t> sizes;
    const unsigned n=w.pairs*w.planes*(g.head_major?g.heads:1);
    dsts.reserve(n);srcs.reserve(n);sizes.reserve(n);
    for(unsigned i=0;i<w.pairs;++i)
        for(unsigned j=0;j<w.planes;++j) {
            const Plane& p=w.plane[j];const Pair& q=w.pair[i];
            for(unsigned k=0;k<(g.head_major?p.heads:1);++k) {
                dsts.push_back(base+p.base+k*p.head_pitch+q.dst*p.page_pitch);
                srcs.push_back(base+p.base+k*p.head_pitch+q.src*p.page_pitch);
                sizes.push_back(p.row_bytes*(g.head_major?1:p.heads));
            }
        }
    cudaMemcpyAttributes attr{};
    attr.srcAccessOrder=cudaMemcpySrcAccessOrderStream;
    size_t index=0;
    CK(cudaMemcpyBatchAsync(dsts.data(),srcs.data(),sizes.data(),sizes.size(),&attr,&index,1,stream));
}
void fused(unsigned char* base,const Work& w,Geometry g,cudaStream_t stream) {
    copy_kernel<<<dim3(w.pairs*w.planes,g.heads),256,0,stream>>>(base,w);
    CK(cudaGetLastError());
}
void dispatch(int path,unsigned char* base,const Work& w,Geometry g,cudaStream_t stream) {
    if(path==0) original(base,w,g,stream);
    else if(path==1) native_batch(base,w,g,stream);
    else fused(base,w,g,stream);
}
double us(Clock::duration d) {return std::chrono::duration<double,std::micro>(d).count();}
double median(std::vector<double> v) {
    std::sort(v.begin(),v.end());
    return v.size()%2?v[v.size()/2]:(v[v.size()/2-1]+v[v.size()/2])*.5;
}
void reference(std::vector<unsigned char>& output,const std::vector<unsigned char>& input,const Work& w) {
    output=input;
    for(unsigned i=0;i<w.pairs;++i)
        for(unsigned j=0;j<w.planes;++j)
            for(unsigned k=0;k<w.plane[j].heads;++k) {
                const Plane& p=w.plane[j];const Pair& q=w.pair[i];
                const uint64_t offset=p.base+k*p.head_pitch;
                std::memcpy(output.data()+offset+q.dst*p.page_pitch,
                            input.data()+offset+q.src*p.page_pitch,p.row_bytes);
            }
}
int main() try {
    cudaDeviceProp prop{};CK(cudaGetDeviceProperties(&prop,0));
    if(prop.major!=8||prop.minor!=9) throw std::runtime_error("SM89 required");
    CK(cudaSetDevice(0));
    cudaStream_t stream{};CK(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
    cudaEvent_t start{},end{};CK(cudaEventCreate(&start));CK(cudaEventCreate(&end));
    const Geometry gs[]={{"page-major-4",4,1,16384,false},{"page-major-64",64,1,16384,false},
        {"head-major-2x8",2,8,16384,true},{"mixed-plane-64",64,1,0,false}};
    const char* paths[]={"direct","native_batch","fused"};
    unsigned comparisons=0;
    std::puts("geometry,pages,payload_bytes,path,samples,cpu_submit_us,event_us,wall_us");
    for(Geometry g:gs) {
        for(unsigned count:{1,4,16}) {
            size_t bytes=0;Work w=geometry_work(g,count,bytes);
            select(w,0);
            Work bad=w;bad.pair[0].dst=bad.pair[0].src;
            if(independent(bad)) throw std::runtime_error("self accepted");
            bad=w;bad.pair[0].dst=PageCount;
            if(independent(bad)) throw std::runtime_error("out of range accepted");
            if(count>1) {
                bad=w;bad.pair[1].dst=bad.pair[0].dst;
                if(independent(bad)) throw std::runtime_error("duplicate accepted");
                bad=w;bad.pair[1].src=bad.pair[0].dst;
                if(independent(bad)) throw std::runtime_error("dependency accepted");
            }
            unsigned char* device=nullptr;CK(cudaMalloc(&device,bytes));
            std::vector<unsigned char> input(bytes),expected(bytes),actual(bytes);
            uint32_t rng=0x9e3779b9u;
            for(auto& b:input) {rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;b=static_cast<unsigned char>(rng);}
            // Verify every path independently on changing indices, including
            // untouched plane padding, source bytes and inter-plane guards.
            for(unsigned v=0;v<5;++v) {
                select(w,v);reference(expected,input,w);
                for(int path=0;path<3;++path) {
                    CK(cudaMemcpyAsync(device,input.data(),bytes,cudaMemcpyHostToDevice,stream));
                    dispatch(path,device,w,g,stream);
                    CK(cudaMemcpyAsync(actual.data(),device,bytes,cudaMemcpyDeviceToHost,stream));
                    CK(cudaStreamSynchronize(stream));
                    if(actual!=expected) throw std::runtime_error(std::string("byte mismatch: ")+g.name+"/"+paths[path]);
                    ++comparisons;
                }
            }
            std::array<std::vector<double>,3> cpu,gpu,wall;
            for(int rep=-5;rep<21;++rep) {
                select(w,static_cast<unsigned>(rep+5));
                for(int i=0;i<3;++i) {
                    int path=(rep+6+i)%3;
                    CK(cudaEventRecord(start,stream));
                    auto t0=Clock::now();
                    dispatch(path,device,w,g,stream);
                    auto t1=Clock::now();
                    CK(cudaEventRecord(end,stream));CK(cudaEventSynchronize(end));
                    auto t2=Clock::now();
                    float ms=0;CK(cudaEventElapsedTime(&ms,start,end));
                    if(rep>=0){cpu[path].push_back(us(t1-t0));gpu[path].push_back(ms*1000.);wall[path].push_back(us(t2-t0));}
                }
            }
            uint64_t payload=0;for(unsigned i=0;i<w.planes;++i) payload+=w.plane[i].row_bytes*w.plane[i].heads*count;
            for(int path=0;path<3;++path)
                std::printf("%s,%u,%llu,%s,%zu,%.4f,%.4f,%.4f\n",g.name,count,
                            static_cast<unsigned long long>(payload),paths[path],cpu[path].size(),
                            median(cpu[path]),median(gpu[path]),median(wall[path]));
            std::fflush(stdout);CK(cudaFree(device));
        }
    }
    CK(cudaEventDestroy(start));CK(cudaEventDestroy(end));CK(cudaStreamDestroy(stream));
    std::fprintf(stderr,"PASS: %u full-allocation byte comparisons; alias rejection checks\n",comparisons);
    return 0;
} catch(const std::exception& e){std::fprintf(stderr,"FAIL: %s\n",e.what());return 1;}

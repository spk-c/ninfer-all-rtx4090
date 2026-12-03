// Experimental SM89 recurrence-only ReplaySSM screen.
// Based on the transition/linear-fold idea in Neroued/ninfer
// 65148de2a033b510028717fb944f5ec2172b2736 (2026-11-25).
// Reuses NInfer's FP32 recurrence and FP16 state load/store primitives.
// Not the public record ABI: no production routing or convolution writes.
#include "ops/linear_attention/gated_delta_net/recurrent.cuh"
#include <algorithm>
#include <array>
#include <cfloat>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <stdexcept>
#include <vector>

namespace {
namespace gdn = ninfer::ops::detail::gated_delta_net;
constexpr int D=128, W=8, H=48, Q=16, L=48, N=L*H;
static_assert(gdn::kDvPerWarp == 4 && gdn::kQkPerLane == 4);
void check(cudaError_t e) { if(e!=cudaSuccess) throw std::runtime_error(cudaGetErrorString(e)); }
template<class T> struct Buffer {
    T* p=nullptr;
    explicit Buffer(size_t n) { check(cudaMalloc(&p,n*sizeof(T))); }
    ~Buffer() { cudaFree(p); }
    Buffer(const Buffer&)=delete;
};
__host__ __device__ unsigned mix(unsigned n) {
    n ^= n>>16; n *= 0x7feb352dU; n ^= n>>15; n *= 0x846ca68bU; return n^(n>>16);
}
__host__ __device__ float pattern(unsigned n) {
    return (static_cast<int>(mix(n)%2001)-1000)*0.00004f;
}
__global__ void init(__half* s, __nv_bfloat16* k, __nv_bfloat16* v, float* g, float* b,
                     int* valid, int mode) {
    for(size_t i=blockIdx.x*blockDim.x+threadIdx.x;i<size_t(N)*D*D;i+=gridDim.x*blockDim.x)
        s[i]=__float2half_rn(pattern(i));
    for(size_t i=blockIdx.x*blockDim.x+threadIdx.x;i<size_t(L)*Q*W*D;i+=gridDim.x*blockDim.x)
        k[i]=__float2bfloat16_rn(pattern(i+193));
    for(size_t i=blockIdx.x*blockDim.x+threadIdx.x;i<size_t(N)*W*D;i+=gridDim.x*blockDim.x)
        v[i]=__float2bfloat16_rn(pattern(i+791)*3);
    for(int i=blockIdx.x*blockDim.x+threadIdx.x;i<N*W;i+=gridDim.x*blockDim.x) {
        const int t=i%W, h=i/W;
        g[i]=mode==1 && t%3==0 ? -50.f : mode==2 && t==2 ? -120.f : -0.02f-(mix(i+61)%1000)*0.001f;
        b[i]=(mix(i+71)%1000)*0.001f;
        if(t==0) valid[h]=mode==3 ? h%(W+1) : W;
    }
}
struct Args {
    const __half* state;
    const __nv_bfloat16* key;
    const __nv_bfloat16* value;
    const float* g;
    const float* beta;
    const int* valid;
    float* delta;
    float* alpha;
    __half* dst;
    unsigned* fallback;
    int commit;
    int heads;
};
__host__ __device__ int key_head(int h) {return (h/H)*Q+(h%H)/3;}
__device__ const __nv_bfloat16* key_at(Args a,int h,int t) {
    return a.key+(key_head(h)*W+t)*D;
}
__device__ int committed(Args a,int h) {return min(a.valid[h],a.commit);}
// Exactly the existing raw-record recurrence arithmetic for the 4-row warp tile.
// A record variant additionally emits pre-solved delta and decay. The complete
// verify/readout path would emit these in place, rather than rerun this kernel.
template<bool Record>
__global__ __launch_bounds__(128,2) void raw_or_record(Args a) {
    int h=blockIdx.x, lane=threadIdx.x%32, warp=threadIdx.x/32;
    int row=blockIdx.y*16+warp*4, col=lane*4;
    int n=Record?a.valid[h]:committed(a,h);
    if(!n) return;
    float state[4][4];
#pragma unroll
    for(int r=0;r<4;++r) gdn::load_qk_lane(state[r],a.state+size_t(h)*D*D+(row+r)*D,col);
    for(int t=0;t<n;++t) {
        auto key=gdn::load_raw_qk_lane(key_at(a,h,t),col);
        gdn::normalize_qk_lane<true>(key.value,lane);
        float alpha=expf(a.g[h*W+t]), beta=a.beta[h*W+t];
        float v=lane<4?__bfloat162float(a.value[(h*W+t)*D+row+lane]):0.f;
        if constexpr(!Record) gdn::apply_gdn_transition(state,key.value,v,a.g[h*W+t],beta);
        else {
            if(row==0 && lane==0) a.alpha[h*W+t]=alpha;
#pragma unroll
            for(int r=0;r<4;++r) {
                float dot=0.f;
#pragma unroll
                for(int c=0;c<4;++c) dot+=state[r][c]*key.value[c];
                dot=ninfer::ops::warp_sum<32>(dot);
                float delta=beta*(__shfl_sync(0xffffffff,v,r)-alpha*dot);
                if(lane==0) a.delta[(h*W+t)*D+row+r]=delta;
#pragma unroll
                for(int c=0;c<4;++c) state[r][c]=alpha*state[r][c]+delta*key.value[c];
            }
        }
    }
    if constexpr(!Record) {
#pragma unroll
        for(int r=0;r<4;++r) gdn::store_qk_lane(state[r],a.dst+size_t(h)*D*D+(row+r)*D,col);
    }
}
// One CTA per state head; precompute suffix decay and normalize each key once.
// FP16 state is widened on load and rounded once on final store.
template<int Warps, int Rows = D>
__global__ __launch_bounds__(Warps*32,2) void linear_fold(Args a) {
    static_assert(D%Rows==0 && Rows%Warps==0);
    int h=blockIdx.x, lane=threadIdx.x%32, warp=threadIdx.x/32, col=lane*4;
    int n=committed(a,h);
    if(!n) return;
    __shared__ float keys[W][D], suffix[W], decay[W], total;
    __shared__ int sequential;
    if(threadIdx.x==0) {
        float product=1.f; int fallback=0;
        for(int t=n-1;t>=0;--t) {
            suffix[t]=product; float alpha=a.alpha[h*W+t]; decay[t]=alpha;
            float next=product*alpha;
            fallback |= !isfinite(next) || (next<FLT_MIN && product>0.f && alpha>0.f);
            product=next;
        }
        total=product; sequential=fallback;
        if(fallback && a.fallback && blockIdx.y==0) atomicAdd(a.fallback,1U);
    }
    __syncthreads();
    for(int t=warp;t<n;t+=Warps) {
        auto key=gdn::load_raw_qk_lane(key_at(a,h,t),col);
        gdn::normalize_qk_lane<true>(key.value,lane);
#pragma unroll
        for(int c=0;c<4;++c) keys[t][col+c]=key.value[c]*(sequential?1.f:suffix[t]);
    }
    __syncthreads();
    for(int row=blockIdx.y*Rows+warp;row<(blockIdx.y+1)*Rows;row+=Warps) {
        float acc[4]; gdn::load_qk_lane(acc,a.state+size_t(h)*D*D+row*D,col);
        if(!sequential)
#pragma unroll
            for(int c=0;c<4;++c) acc[c]*=total;
        for(int t=0;t<n;++t) {
            float delta=a.delta[(h*W+t)*D+row];
#pragma unroll
            for(int c=0;c<4;++c) {
                if(sequential) acc[c]=fmaf(decay[t],acc[c],delta*keys[t][col+c]);
                else acc[c]=fmaf(delta,keys[t][col+c],acc[c]);
            }
        }
        gdn::store_qk_lane(acc,a.dst+size_t(h)*D*D+row*D,col);
    }
}
// Check all heads and every state element, including untouched zero-commit rows.
__global__ void compare_all(Args a, const __half* reference, const __half* candidate,
                            unsigned* counts) {
    for(size_t i=blockIdx.x*blockDim.x+threadIdx.x;i<size_t(a.heads)*D*D;i+=gridDim.x*blockDim.x) {
        float x=__half2float(reference[i]), y=__half2float(candidate[i]);
        int h=int(i/(D*D));
        bool same=(x==y);
        bool bad=!isfinite(x)||!isfinite(y)||fabsf(x-y)>0.000125f;
        if(committed(a,h)==0) bad|=x!=__half2float(a.state[i])||y!=__half2float(a.state[i]);
        if(!same)atomicAdd(counts,1U);
        if(bad)atomicAdd(counts+1,1U);
    }
}
template<class F> float measure(F f) {
    cudaEvent_t x,y;check(cudaEventCreate(&x));check(cudaEventCreate(&y));
    for(int i=0;i<5;++i) f(); check(cudaDeviceSynchronize());
    std::vector<float> times;
    for(int i=0;i<25;++i) {
        check(cudaEventRecord(x)); f(); check(cudaEventRecord(y));check(cudaEventSynchronize(y));
        float ms;check(cudaEventElapsedTime(&ms,x,y));times.push_back(ms*1000);
    }
    check(cudaEventDestroy(x));check(cudaEventDestroy(y));
    std::sort(times.begin(),times.end());return times[times.size()/2];
}
template<class T> std::vector<T> copy(const T* p,size_t n) {
    std::vector<T> out(n);check(cudaMemcpy(out.data(),p,n*sizeof(T),cudaMemcpyDeviceToHost));return out;
}
// Independent double-precision sequential recurrence, including actual input
// quantization and final FP16 rounding. Every output coordinate of selected
// value heads is checked, not just a scalar checksum.
bool oracle(Args a,int head,const __half* ref,const __half* candidate) {
    auto s=copy(a.state+size_t(head)*D*D,D*D);
    auto k=copy(a.key+key_head(head)*W*D,W*D);
    auto v=copy(a.value+head*W*D,W*D);
    auto g=copy(a.g+head*W,W), b=copy(a.beta+head*W,W);
    int n=std::min(copy(a.valid+head,1)[0],a.commit);
    auto r=copy(ref+size_t(head)*D*D,D*D), c=copy(candidate+size_t(head)*D*D,D*D);
    std::vector<double> state(D*D);
    for(int i=0;i<D*D;++i) state[i]=__half2float(s[i]);
    if(n==0) {
        for(int i=0;i<D*D;++i) if(__half2float(r[i])!=__half2float(s[i])||__half2float(c[i])!=__half2float(s[i])) return false;
        return true;
    }
    for(int t=0;t<n;++t) {
        double key[D],norm=1e-6;
        for(int j=0;j<D;++j){key[j]=__bfloat162float(k[t*D+j]);norm+=key[j]*key[j];}
        for(double& x:key)x/=std::sqrt(norm);
        double alpha=std::exp(double(g[t]));
        for(int i=0;i<D;++i) {
            double dot=0; for(int j=0;j<D;++j) dot+=state[i*D+j]*key[j];
            double d=double(b[t])*(__bfloat162float(v[t*D+i])-alpha*dot);
            for(int j=0;j<D;++j) state[i*D+j]=alpha*state[i*D+j]+d*key[j];
        }
    }
    double em=0,base=0,diff=0;
    for(int i=0;i<D*D;++i) {
        double want=__half2float(__float2half_rn(float(state[i])));
        double cv=__half2float(c[i]),rv=__half2float(r[i]);
        if(!std::isfinite(cv)||!std::isfinite(rv))return false;
        em=std::max(em,std::abs(cv-want));base=std::max(base,std::abs(rv-want));diff=std::max(diff,std::abs(cv-rv));
    }
    std::printf("oracle head=%d commit=%d base_err=%.9g candidate_err=%.9g difference=%.9g\n",head,n,base,em,diff);
    return em<=0.000125 && base<=0.000125 && diff<=0.000125;
}
}
int main() try {
    size_t sz=size_t(N)*D*D;
    Buffer<__half> s(sz),ref(sz),out(sz);
    Buffer<__nv_bfloat16> k(size_t(L)*Q*W*D),v(size_t(N)*W*D);
    Buffer<float> g(N*W),b(N*W),delta(size_t(N)*W*D),alpha(N*W);
    Buffer<int> valid(N);Buffer<unsigned> fallback(1), counts(2);
    bool pass=true;
    for(int mode=0;mode<4;++mode) {
        init<<<1024,256>>>(s.p,k.p,v.p,g.p,b.p,valid.p,mode);check(cudaDeviceSynchronize());
        Args a{s.p,k.p,v.p,g.p,b.p,valid.p,delta.p,alpha.p,ref.p,nullptr,W,N};
        raw_or_record<true><<<dim3(N,8),128>>>(a);check(cudaDeviceSynchronize());
        for(int commit=0;commit<=W;++commit) {
            a.commit=commit;a.dst=ref.p;a.fallback=nullptr;
            check(cudaMemcpy(ref.p,s.p,sz*2,cudaMemcpyDeviceToDevice));
            check(cudaMemcpy(out.p,s.p,sz*2,cudaMemcpyDeviceToDevice));
            raw_or_record<false><<<dim3(N,8),128>>>(a);
            a.dst=out.p;a.fallback=fallback.p;check(cudaMemset(fallback.p,0,4));
            linear_fold<8><<<N,256>>>(a);check(cudaDeviceSynchronize());
            unsigned count=copy(fallback.p,1)[0];
            std::printf("mode=%d commit=%d fallback_heads=%u\n",mode,commit,count);
            if(mode==1 && commit>=7 && count==0)pass=false;
            if(mode==0 && count!=0)pass=false;
            for(int head:{0,1,7,48,2303}) pass=oracle(a,head,ref.p,out.p)&&pass;
            check(cudaMemset(counts.p,0,8));
            compare_all<<<1024,256>>>(a,ref.p,out.p,counts.p);
            auto errors=copy(counts.p,2); pass &= errors[1]==0;
            std::printf("all-state comparison changed=%u violations=%u\n",errors[0],errors[1]);
            // Every alternative tile has to qualify before being timed.
            for(int variant=0;variant<3;++variant) {
                check(cudaMemcpy(out.p,s.p,sz*2,cudaMemcpyDeviceToDevice));
                a.fallback=nullptr;
                if(variant==0)linear_fold<4><<<N,128>>>(a);
                else if(variant==1)linear_fold<4,32><<<dim3(N,4),128>>>(a);
                else linear_fold<8,64><<<dim3(N,2),256>>>(a);
                check(cudaMemset(counts.p,0,8));
                compare_all<<<1024,256>>>(a,ref.p,out.p,counts.p);
                auto result=copy(counts.p,2); pass &= result[1]==0;
                std::printf("alternative=%d changed=%u violations=%u\n",variant,result[0],result[1]);
            }
            // In-place writeback must not change any other state row.
            check(cudaMemcpy(out.p,s.p,sz*2,cudaMemcpyDeviceToDevice));
            Args inplace=a; inplace.state=out.p;
            linear_fold<8><<<N,256>>>(inplace);
            check(cudaMemset(counts.p,0,8));
            compare_all<<<1024,256>>>(a,ref.p,out.p,counts.p);
            auto result=copy(counts.p,2);pass &= result[1]==0;
            std::printf("inplace changed=%u violations=%u\n",result[0],result[1]);
            if(mode==0 && (commit==1||commit==4||commit==8)) {
                a.fallback=nullptr;
                float base=measure([&]{a.dst=ref.p;raw_or_record<false><<<dim3(N,8),128>>>(a);});
                float f4=measure([&]{a.dst=out.p;linear_fold<4><<<N,128>>>(a);});
                float f8=measure([&]{a.dst=out.p;linear_fold<8><<<N,256>>>(a);});
                float t32=measure([&]{a.dst=out.p;linear_fold<4,32><<<dim3(N,4),128>>>(a);});
                float t64=measure([&]{a.dst=out.p;linear_fold<8,64><<<dim3(N,2),256>>>(a);});
                float rec=measure([&]{raw_or_record<true><<<dim3(N,8),128>>>(a);});
                std::printf("timing commit=%d raw_fold_us=%.3f linear4_us=%.3f linear8_us=%.3f tile32_us=%.3f tile64_us=%.3f record_only_us=%.3f\n",commit,base,f4,f8,t32,t64,rec);
            }
        }
    }
    std::printf("qualification=%s\n",pass?"PASS":"FAIL");
    return pass?0:1;
} catch(const std::exception& e){std::fprintf(stderr,"%s\n",e.what());return 2;}

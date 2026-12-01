// Native teacher-forced Inkling probe. Builds against each source tree's own executor ABI.
// Input is whitespace-separated integer IDs: prompt, then forced continuation.
#include "artifact/reader.h"
#include "core/device.h"
#include "models/inkling2/executor.h"
#include "models/inkling2/model.h"
#include <cuda_runtime.h>
#include <algorithm>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <span>
#include <stdexcept>
#include <vector>
int main(int argc,char** argv) {
    using namespace ninfer;
    if(argc!=6){std::cerr<<"usage: probe ARTIFACT IDS PROMPT_LEN CHUNK OUTPUT\n";return 2;}
    try {
        const auto n=std::stoul(argv[3]),chunk=std::stoul(argv[4]);
        if(!n||!chunk||chunk>4096)throw std::runtime_error("invalid prompt/chunk");
        std::ifstream in(argv[2]); std::vector<std::int32_t> ids; std::int32_t id;
        while(in>>id)ids.push_back(id);
        if(!in.eof()||ids.size()<n||ids.size()>n+32)throw std::runtime_error("invalid IDs");
        DeviceContext device(0); device.bind_to_current_thread();
        artifact::Reader reader(argv[1]);
        auto model=models::inkling2::load_model(reader,{.artifact=argv[1]},device);
        const auto domain=model->resources().public_token_count;
        for(auto t:ids)if(t<0||std::uint64_t(t)>=domain)throw std::runtime_error("out of domain");
        models::inkling2::ExecutorOptions opt;
        opt.max_context=65536;opt.prefill_chunk=static_cast<std::uint32_t>(chunk);opt.sequences=1;
        opt.kv_cache=KvCacheStorage::RotatedLloyd4KeyInt4Value;
        opt.cuda_graphs=true;
        models::inkling2::Executor ex(*model,device,opt);ex.warm_up();
        std::vector<std::vector<std::uint16_t>> reference;
        const std::uint32_t seq=0;
        for(int repeat=0;repeat<2;++repeat){
            ex.reset(0);
            for(std::size_t pos=0;pos<n;){
                auto count=std::min<std::size_t>(chunk,n-pos);
                ex.forward(0,std::span<const std::int32_t>(ids.data()+pos,count),pos+count==n?1:0);
                pos+=count;
            }
            for(std::size_t j=0;j<=ids.size()-n;++j){
                if(j)ex.decode(std::span<const std::uint32_t>(&seq,1),std::span<const std::int32_t>(ids.data()+n+j-1,1));
                auto t=ex.logits(1);std::vector<std::uint16_t> row(static_cast<std::size_t>(t.ne[0]));
                CUDA_CHECK(cudaStreamSynchronize(ex.head_stream()));
                CUDA_CHECK(cudaMemcpy(row.data(),t.data,row.size()*2,cudaMemcpyDeviceToHost));
                if(!repeat)reference.push_back(std::move(row));
                else if(reference[j]!=row)throw std::runtime_error("repeat not bit-exact");
            }
        }
        std::ofstream out(argv[5],std::ios::binary);
        for(const auto& row:reference)out.write(reinterpret_cast<const char*>(row.data()),row.size()*2);
        if(!out)throw std::runtime_error("write failed");
        std::cout<<"vocab "<<reference[0].size()<<" domain "<<domain<<" rows "<<reference.size()<<" repeats_exact true\n";
        return 0;
    } catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}

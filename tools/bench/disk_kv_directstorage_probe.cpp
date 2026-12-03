// Windows DirectStorage disk-tier probe using the actual DiskKVBridge and CRC path.
// Warm file reads only; not a cold NVMe or model throughput claim.
#include "core/disk_kv_bridge.h"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <random>
#include <stdexcept>
#include <vector>
#include <windows.h>
#include <dstorage.h>

using namespace ninfer;
namespace {
constexpr size_t stride=1671168; // observed RK8V4 host KV page group
constexpr int pages=128;
DiskKVIdentity identity(int i) {return {uint64_t(i+1),uint64_t(i*17+2),71U,uint32_t((i+1)*64)};}
void require(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
std::vector<std::byte> data(int i){
    std::vector<std::byte> p(stride);
    unsigned x=unsigned(i+1);
    for(auto& b:p){x^=x<<13;x^=x>>17;x^=x<<5;b=std::byte(x&255U);}
    return p;
}
void reader_contract(const std::filesystem::path& root) {
    auto file=root/"ranges.bin";
    auto payload=data(19);
    {std::ofstream f(file,std::ios::binary);f.write(reinterpret_cast<const char*>(payload.data()),payload.size());require(bool(f),"write fixture");}
    auto reader=DirectStorageReader::open();
    std::vector<std::byte> output(stride,std::byte{0x5a});
    auto initial=output;
    std::vector<FileRangeRead> bad{{0,output},{0,{}}};
    require(!reader->read(file.string(),bad)&&output==initial,"invalid later range did not leave destination untouched");
    std::vector<FileRangeRead> good{{0,output}};
    require(reader->read(file.string(),good)&&output==payload,"valid read after invalid batch");
    std::vector<FileRangeRead> outside{{uint64_t(stride)*2,output}};
    require(!reader->read(file.string(),outside),"out-of-file read must fail");
    require(reader->read(file.string(),good)&&output==payload,"valid read after I/O error");
    require(reader->read(file.string(),{}),"empty batch");
    std::puts("reader_contract=PASS");
}
}
int main(int argc,char** argv) try {
    require(argc==2,"usage: disk_kv_directstorage_probe <fresh-directory>");
    const auto root=std::filesystem::absolute(argv[1]);
    require(std::filesystem::create_directory(root),"fresh output directory required");
    reader_contract(root);
    DiskKVBridge::Options opts{.base_path=(root/"cache").string(),.main_page_stride=stride,
                               .capacity_bytes=512ULL<<20};
    std::vector<std::byte> expected(size_t(pages)*stride),output(expected.size());
    std::vector<DiskKVIdentity> ids;
    {
        DiskKVBridge bridge(opts);
        for(int i=0;i<pages;++i){
            ids.push_back(identity(i));auto p=data(i);
            std::copy(p.begin(),p.end(),expected.begin()+size_t(i)*stride);
            require(bridge.spill_page_sync(ids.back(),DiskKVKind::MainKV,p),"spill");
        }
    }
    // Diagnose the actual writable store's file-sharing compatibility.
    {
        IDStorageFactory* factory=nullptr;
        require(SUCCEEDED(DStorageGetFactory(__uuidof(IDStorageFactory),
                                            reinterpret_cast<void**>(&factory))),"factory");
        auto path=root/"cache"/"diskkv_main";
        auto probe_open=[&] {
            IDStorageFile* f=nullptr;
            HRESULT hr=factory->OpenFile(path.c_str(),__uuidof(IDStorageFile),
                                        reinterpret_cast<void**>(&f));
            if(f){f->Close();f->Release();}
            return static_cast<unsigned long>(hr);
        };
        auto closed=probe_open();
        unsigned long opened;
        {DiskKVBridge bridge(opts); opened=probe_open();}
        std::printf("direct_open_closed=0x%08lx direct_open_writable=0x%08lx\n",closed,opened);
        factory->Release();
    }
    for(int count:{8,32,128}) {
        for(int rep=0;rep<4;++rep){
            for(int j=0;j<2;++j){
                bool direct=(rep+j)%2;opts.direct_storage=direct;
                DiskKVBridge bridge(opts);
                auto selected=std::span(ids).first(count);
                auto dst=std::span(output).first(size_t(count)*stride);
                require(bridge.restore_pages(selected,DiskKVKind::MainKV,dst),"warmup restore");
                std::vector<double> samples;
                for(int n=0;n<5;++n){
                    auto begin=std::chrono::steady_clock::now();
                    require(bridge.restore_pages(selected,DiskKVKind::MainKV,dst),"timed restore");
                    auto end=std::chrono::steady_clock::now();
                    samples.push_back(std::chrono::duration<double>(end-begin).count());
                    require(std::equal(dst.begin(),dst.end(),expected.begin()),"byte mismatch");
                }
                std::sort(samples.begin(),samples.end());
                auto s=bridge.stats();
                std::printf("pages=%d rep=%d direct=%d median_ms=%.4f GBps=%.4f direct_batches=%llu fallback_batches=%llu\n",
                    count,rep,direct,samples[2]*1000,dst.size()/samples[2]/1e9,
                    (unsigned long long)s.direct_restore_batches,(unsigned long long)s.direct_fallback_batches);
                require(!direct||(s.direct_restore_batches==6&&s.direct_fallback_batches==0),"DirectStorage silently fell back");
                if(direct){
                    std::vector<DiskKVIdentity> missing{ids[0],identity(pages+1)};
                    require(!bridge.restore_pages(missing,DiskKVKind::MainKV,std::span(output).first(2*stride)),"missing range");
                    require(bridge.stats().direct_fallback_batches==1,"missing range fallback counter");
                    require(bridge.restore_pages(selected,DiskKVKind::MainKV,dst),"restore after missing");
                }
            }
        }
    }
    std::puts("qualification=PASS");
    return 0;
} catch(const std::exception& e){std::fprintf(stderr,"%s\n",e.what());return 1;}

#include "nfc_screen_control.h"
#include "nfc_screen_candidate.h"
#include <utf8proc/utf8proc.h>
#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

namespace old = ninfer::text::nfc_screen_control;
namespace next = ninfer::text::nfc_screen_candidate;

std::string oracle(std::string_view s) {
    utf8proc_uint8_t* out = nullptr;
    auto size = utf8proc_map(reinterpret_cast<const utf8proc_uint8_t*>(s.data()),
        static_cast<utf8proc_ssize_t>(s.size()), &out,
        static_cast<utf8proc_option_t>(UTF8PROC_STABLE | UTF8PROC_COMPOSE));
    if(size<0) throw std::invalid_argument("invalid UTF8");
    std::string result(reinterpret_cast<char*>(out),static_cast<std::size_t>(size));
    std::free(out);
    return result;
}
template<class F> bool rejects(F f,std::string_view s) {
    try { (void)f(s); return false; } catch(const std::invalid_argument&) { return true; }
}
void check(std::string_view s) {
    if(rejects(oracle,s)) {
        if(!rejects(old::normalize_nfc,s)||!rejects(next::normalize_nfc,s))
            throw std::runtime_error("invalid input accepted");
    } else {
        const auto expected=oracle(s);
        if(old::normalize_nfc(s)!=expected || next::normalize_nfc(s)!=expected)
            throw std::runtime_error("NFC oracle mismatch");
    }
}
void correctness() {
    const std::vector<std::string> units={"", "a", "\0", "\r\n", "\xC3\xA4", "e\xCC\x81",
        "\xCC\x81\xCC\xA7", "\xE1\x84\x80\xE1\x85\xA1\xE1\x86\xA8",
        "\xF0\x9F\x98\x80", "\xE4\xB8\xAD", "\xC0\x80", "\xED\xA0\x80",
        "\xFF", "\xF0\x9F", "\x80", "\xE2\x84\xAB"};
    std::size_t checks=0;
    for(std::size_t a=0;a<40;++a) for(std::size_t b=0;b<17;++b) {
        for(const auto& unit:units) {
            std::string s(a,'x'); s+=unit; s+=std::string(b,'e');
            check(s); ++checks;
        }
    }
    std::mt19937 rng(40117);
    for(int i=0;i<20000;++i) {
        std::string s;
        const auto n=rng()%80;
        for(unsigned j=0;j<n;++j) {
            if(rng()%5==0) s+=units[rng()%units.size()];
            else s+=static_cast<char>(rng()%128);
        }
        check(s);++checks;
    }
    std::cout<<"oracle_checks,"<<checks<<'\n';
}
template<class F> double timed(F f,const std::string& data,int calls,const std::string& expected) {
    const auto start=std::chrono::steady_clock::now();
    for(int i=0;i<calls;++i) {
        auto result=f(data);
        if(result!=expected) throw std::runtime_error("timed output differs");
    }
    return std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count()/calls;
}
void bench(const char* label,const std::string& data) {
    check(data);
    auto expected=oracle(data);
    const int calls=data.size()<1024?4096:32;
    std::vector<double>a,b;
    for(int i=0;i<21;++i) {
        double x,y;
        if(i%2==0){x=timed(old::normalize_nfc,data,calls,expected);y=timed(next::normalize_nfc,data,calls,expected);}
        else{y=timed(next::normalize_nfc,data,calls,expected);x=timed(old::normalize_nfc,data,calls,expected);}
        a.push_back(x);b.push_back(y);
        std::cout<<"sample,"<<label<<','<<i<<','<<x<<','<<y<<'\n';
    }
    std::sort(a.begin(),a.end());std::sort(b.begin(),b.end());
    std::cout<<"summary,"<<label<<','<<data.size()<<','<<a[10]<<','<<b[10]<<std::endl;
}
int main(int argc,char** argv){
    try{
        correctness();
        if(argc==2 && std::string_view(argv[1])=="--correctness-only")return 0;
        std::string ascii,mixed,dense;
        for(int i=0;i<8192;++i){
            ascii+="    auto result = execute(input); // code tool response\r\n";
            mixed+="    auto result = execute(input); // Gr\xC3\xBC\xC3\x9F" "e e\xCC\x81\r\n";
            dense+="\xE4\xB8\xAD\xE6\x96\x87\xF0\x9F\x98\x80" "e\xCC\x81";
        }
        bench("short-ascii","auto result = execute(input);");
        bench("long-ascii",ascii);
        bench("mixed",mixed);
        bench("unicode-dense",dense);
        return 0;
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}

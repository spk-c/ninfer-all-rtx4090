#include "ngram_lazy_control.h"
#include "models/qwen3_5/program/ngram_proposer.h"
#include "ngram_lazy_candidate.h"

#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <random>
#include <string>

using Old = ninfer::models::qwen3_5::ngram_screen_control::NgramProposer;
using Live = ninfer::models::qwen3_5::detail::NgramProposer;
using New = ninfer::models::qwen3_5::ngram_screen_candidate::NgramProposer;
using Clock = std::chrono::steady_clock;
using Tokens = std::vector<std::int32_t>;
struct Query { Tokens history; std::uint32_t maximum, minimum; };

template<class A, class B>
void same(const A& a, const B& b) {
    if (a.tokens != b.tokens || a.matched != b.matched || a.source != b.source ||
        a.offset != b.offset || a.kind != b.kind || a.archived != b.archived)
        throw std::runtime_error("proposal identity mismatch");
}

template<class T>
std::uint64_t checksum(const T& index, const std::vector<Query>& queries, int loops) {
    std::uint64_t hash = 14695981039346656037ULL;
    for (int i=0; i<loops; ++i) {
        for (const auto& q : queries) {
            const auto m = index.propose(q.history, q.maximum, q.minimum);
            hash = (hash ^ m.matched) * 1099511628211ULL;
            hash = (hash ^ m.tokens.size()) * 1099511628211ULL;
            for (auto t : m.tokens) hash = (hash ^ static_cast<std::uint32_t>(t)) * 1099511628211ULL;
        }
    }
    return hash;
}

void run(const std::string& label, const Tokens& data, std::size_t capacity,
         std::size_t buckets, std::uint32_t seed) {
    Old old(capacity,buckets);
    New candidate(capacity,buckets);
    old.set_boundaries({248046});
    candidate.set_boundaries({248046});
    // Identical bulk index, including boundaries, ring overwrites and bucket pressure.
    old.ingest(data);
    candidate.ingest(data);
    std::mt19937 rng(seed);
    std::vector<Query> queries;
    std::size_t hits=0, misses=0;
    for (int i=0; i<4096; ++i) {
        const auto n = 4U + rng()%61U;
        const auto lower = data.size() > capacity-2 ? data.size()-(capacity-2) : 0;
        const auto end = lower+n+rng()%(data.size()-lower-n+1);
        Query q{Tokens(data.begin()+end-n, data.begin()+end),
                static_cast<std::uint32_t>(i%7==0 ? 0 : (i%5==0 ? 63 : 26)),
                static_cast<std::uint32_t>(i%3==0 ? 4 : 12)};
        if (i%4==0) q.history.back() = 249999;
        const auto a=old.propose(q.history,q.maximum,q.minimum);
        const auto b=candidate.propose(q.history,q.maximum,q.minimum);
        same(a,b);
        same(old.propose_for_round(q.history,q.maximum,7,q.minimum),
             candidate.propose_for_round(q.history,q.maximum,7,q.minimum));
        if (a.tokens.empty()) ++misses; else ++hits;
        queries.push_back(std::move(q));
    }
    // Timed fixed queries, prewarmed; alternate order every paired sample.
    constexpr int loops=8, samples=21;
    const auto expected=checksum(old,queries,loops);
    if (checksum(candidate,queries,loops)!=expected) throw std::runtime_error("warmup mismatch");
    std::vector<double> a_times,b_times;
    auto measure=[&](const auto& index, std::vector<double>& times) {
        const auto start=Clock::now();
        const auto hash=checksum(index,queries,loops);
        const auto stop=Clock::now();
        if (hash!=expected) throw std::runtime_error("timed checksum mismatch");
        times.push_back(std::chrono::duration<double,std::nano>(stop-start).count()/
                        (loops*queries.size()));
    };
    for(int rep=0;rep<samples;++rep) {
        if(rep%2==0) {measure(old,a_times);measure(candidate,b_times);}
        else {measure(candidate,b_times);measure(old,a_times);}
        std::cout << "sample," << label << ',' << rep << ',' << a_times.back()
                  << ',' << b_times.back() << '\n';
    }
    std::sort(a_times.begin(),a_times.end());
    std::sort(b_times.begin(),b_times.end());
    std::cout << "summary," << label << ',' << data.size() << ',' << hits << ',' << misses
              << ',' << a_times[samples/2] << ',' << b_times[samples/2]
              << ',' << expected << std::endl;
}

// Mutating index differential: preserve proposal identity through append,
// explicit boundaries, collisions, source endings and overwritten ring positions.
void live_differential() {
    Old old(128,8);
    Live live(128,8);
    New candidate(128,8);
    old.set_boundaries({7});
    live.set_boundaries({7});
    candidate.set_boundaries({7});
    std::mt19937 rng(72309);
    Tokens ledger;
    std::size_t checks=0, hits=0;
    for (int step=0; step<100000; ++step) {
        const auto token = rng()%37==0 ? -1 : static_cast<int>(rng()%9);
        old.append(token); live.append(token); candidate.append(token);
        ledger.push_back(token);
        if (ledger.size()<64) continue;
        const auto length=4U+rng()%61U;
        const auto lower=ledger.size()>128 ? ledger.size()-128 : 0;
        const auto end=lower+length+rng()%(ledger.size()-lower-length+1);
        const auto history=std::span<const std::int32_t>(ledger).subspan(end-length,length);
        const auto maximum=static_cast<std::uint32_t>(rng()%66);
        const auto minimum=static_cast<std::uint32_t>(4+rng()%13);
        const auto a=old.propose(history,maximum,minimum);
        same(a,live.propose(history,maximum,minimum));
        same(a,candidate.propose(history,maximum,minimum));
        const auto r=old.propose_for_round(history,maximum,7,minimum);
        same(r,live.propose_for_round(history,maximum,7,minimum));
        same(r,candidate.propose_for_round(history,maximum,7,minimum));
        ++checks;
        hits+=!a.tokens.empty();
    }
    if (!hits) throw std::runtime_error("mutation differential must exercise actual proposals");
    std::cout << "mutation_parity," << checks << ',' << hits << std::endl;
}

int main(int argc,char** argv) {
    try {
        if(argc!=2) throw std::runtime_error("usage: probe corpus.ids");
        std::ifstream input(argv[1]);
        Tokens corpus;
        std::int32_t token;
        while(input>>token) corpus.push_back(token);
        if(corpus.size()<64) throw std::runtime_error("corpus too short");
        Tokens code(196608);
        for(std::size_t i=0;i<code.size();++i) code[i]=corpus[i%corpus.size()];
        Tokens random(196608);
        std::mt19937 rng(62491);
        for(auto& t:random) t=1+rng()%150000;
        Tokens mixed(196608);
        for(std::size_t i=0;i<mixed.size();++i) {
            mixed[i]=i%1024<768 ? corpus[i%corpus.size()] : 1+rng()%150000;
            if(i%257==0) mixed[i]=248046;
        }
        Tokens collision(20000);
        for(auto& t:collision) t=rng()%9;
        for(std::size_t i=0;i<collision.size();i+=37) collision[i]=-1;
        std::cout << std::setprecision(10);
        run("repeated-corpus",code,1U<<20,1U<<19,1);
        run("mixed-boundaries",mixed,1U<<20,1U<<19,2);
        run("random",random,1U<<20,1U<<19,3);
        run("wrapped-collisions",collision,128,8,4);
        live_differential();
        return 0;
    } catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}

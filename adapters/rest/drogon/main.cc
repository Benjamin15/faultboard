// L'API en C++, avec Drogon et ses coroutines. JsonCpp lit les commandes.
#include <drogon/drogon.h>

#include <atomic>
#include <cstdlib>
#include <optional>
#include <string>
#include <vector>

using namespace drogon;

namespace
{
const std::string upstream = std::getenv("FB_UPSTREAM");

HttpResponsePtr reply(HttpStatusCode status, const Json::Value &body)
{
    auto response = HttpResponse::newHttpJsonResponse(body);
    response->setStatusCode(status);
    return response;
}

HttpResponsePtr failure(HttpStatusCode status, const char *message)
{
    Json::Value body;
    body["error"] = message;
    return reply(status, body);
}

bool isText(const Json::Value &value, size_t longest)
{
    return value.isString() && !value.asString().empty() && value.asString().size() <= longest;
}

bool isWithin(const Json::Value &value, int smallest, int largest)
{
    return value.isInt() && value.asInt() >= smallest && value.asInt() <= largest;
}

std::optional<Json::Value> receiptFor(const Json::Value &order)
{
    if (!order.isObject() || !isText(order["customer"], 64))
        return std::nullopt;
    const auto &items = order["items"];
    if (!items.isArray() || items.empty() || items.size() > 100)
        return std::nullopt;
    Json::Int64 count = 0, total = 0;
    for (const auto &item : items)
    {
        if (!item.isObject() || !isText(item["sku"], 1000) || !isWithin(item["quantity"], 1, 1000) ||
            !isWithin(item["price_cents"], 0, 1'000'000))
            return std::nullopt;
        count += item["quantity"].asInt();
        total += item["quantity"].asInt64() * item["price_cents"].asInt64();
    }
    Json::Value receipt;
    receipt["customer"] = order["customer"];
    receipt["count"] = count;
    receipt["total_cents"] = total;
    return receipt;
}

// Un HttpClient de Drogon n'a qu'une connexion, donc un appel à la fois. Chaque thread garde
// les siens et en ouvre un nouveau quand ils sont tous occupés.
class Upstream
{
  public:
    Upstream()
    {
        if (idle.empty())
            client_ = HttpClient::newHttpClient(upstream, trantor::EventLoop::getEventLoopOfCurrentThread());
        else
        {
            client_ = std::move(idle.back());
            idle.pop_back();
        }
    }
    ~Upstream()
    {
        idle.push_back(std::move(client_));
    }
    HttpClient *operator->() const
    {
        return client_.get();
    }

  private:
    static thread_local std::vector<HttpClientPtr> idle;
    HttpClientPtr client_;
};
thread_local std::vector<HttpClientPtr> Upstream::idle;

// À la demande d'arrêt, Drogon quitte tout de suite et perd les requêtes en cours. On les compte
// donc, pour ne partir qu'une fois la dernière terminée.
std::atomic<int> waiting = 0;
std::atomic<bool> stopping = false;

struct Waiting
{
    Waiting()
    {
        ++waiting;
    }
    ~Waiting()
    {
        --waiting;
    }
};

void quitWhenCalm()
{
    static int calm = 0;
    calm = stopping && waiting == 0 ? calm + 1 : 0;
    if (calm == 2)  // un tour de plus, le temps que la dernière réponse parte
        app().quit();
}

Task<HttpResponsePtr> readProduct(HttpRequestPtr, std::string id)
{
    Waiting inProgress;
    Upstream client;
    auto request = HttpRequest::newHttpRequest();
    request->setPath("/products/" + id);
    try
    {
        const auto answer = co_await client->sendRequestCoro(request, 30.0);
        const auto product = answer->getJsonObject();
        if (answer->getStatusCode() != k200OK || !product)
            co_return failure(k502BadGateway, "bad upstream answer");
        Json::Value body = *product;
        body["price_with_tax_cents"] = body["price_cents"].asInt() * 6 / 5;
        co_return reply(k200OK, body);
    }
    catch (const HttpException &)
    {
        co_return failure(k502BadGateway, "upstream unreachable");
    }
}
}  // namespace

int main()
{
    app().registerHandler(
        "/health",
        [](const HttpRequestPtr &, std::function<void(const HttpResponsePtr &)> &&answer) {
            Json::Value body;
            body["status"] = "ok";
            answer(reply(k200OK, body));
        },
        {Get});
    app().registerHandler(
        "/orders",
        [](const HttpRequestPtr &request, std::function<void(const HttpResponsePtr &)> &&answer) {
            const auto order = request->getJsonObject();
            const auto receipt = order ? receiptFor(*order) : std::nullopt;
            answer(receipt ? reply(k201Created, *receipt) : failure(k400BadRequest, "invalid order"));
        },
        {Post});
    app().registerHandler("/products/{id}", &readProduct, {Get});

    app().getLoop()->runEvery(0.1, quitWhenCalm);
    app()
        .setTermSignalHandler([] { stopping = true; })
        .addListener("0.0.0.0", 8000)
        .setThreadNum(std::stoul(std::getenv("FB_CPUS")))
        .setLogLevel(trantor::Logger::kWarn)
        .run();
}

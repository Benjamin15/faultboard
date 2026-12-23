// L'API avec ASP.NET Core, en « minimal API ». Les attributs valident les commandes.
using System.ComponentModel.DataAnnotations;
using System.Text.Json;
using System.Text.Json.Serialization;

var builder = WebApplication.CreateSlimBuilder(args);
builder.WebHost.UseUrls("http://0.0.0.0:8000");
builder.Logging.SetMinimumLevel(LogLevel.Warning);
builder.Services.AddValidation();
builder.Services.AddHttpClient("upstream", client =>
    client.BaseAddress = new Uri(Environment.GetEnvironmentVariable("FB_UPSTREAM")!));
builder.Services.ConfigureHttpJsonOptions(options =>
{
    options.SerializerOptions.PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower;
    options.SerializerOptions.RespectNullableAnnotations = true;
    options.SerializerOptions.RespectRequiredConstructorParameters = true;
    options.SerializerOptions.NumberHandling = JsonNumberHandling.Strict;
});

var app = builder.Build();

app.MapGet("/health", () => new Health("ok"));

app.MapPost("/orders", (Order order) =>
{
    // La validation intégrée ignore un null glissé dans une liste : sans cette ligne, il donne une erreur 500.
    if (order.Items.Any(item => item is null)) return Results.BadRequest();
    return Results.Json(
        new Receipt(
            order.Customer,
            order.Items.Sum(item => item.Quantity),
            order.Items.Sum(item => (long)item.Quantity * item.PriceCents)),
        statusCode: StatusCodes.Status201Created);
});

app.MapGet("/products/{id}", async (string id, IHttpClientFactory clients, CancellationToken stop) =>
{
    var product = await clients.CreateClient("upstream").GetFromJsonAsync<Product>(
        $"/products/{Uri.EscapeDataString(id)}", Product.Json, stop);
    return new TaxedProduct(product!.Id, product.Name, product.PriceCents, product.PriceCents * 6 / 5);
});

app.Run();

public record Health(string Status);

public record Item(
    [Required, MinLength(1)] string Sku,
    [Range(1, 1000)] int Quantity,
    [Range(0, 1_000_000)] int PriceCents);

public record Order(
    [Required, StringLength(64, MinimumLength = 1)] string Customer,
    [Required, MinLength(1), MaxLength(100)] List<Item> Items);

public record Receipt(string Customer, int Count, long TotalCents);

public record Product(string Id, string Name, int PriceCents)
{
    public static readonly JsonSerializerOptions Json =
        new(JsonSerializerDefaults.Web) { PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower };
}

public record TaxedProduct(string Id, string Name, int PriceCents, int PriceWithTaxCents);

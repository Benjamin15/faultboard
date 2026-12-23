package api;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.util.List;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestClient;

/** L'API avec Spring Boot : Spring MVC, Jackson et Jakarta Validation. */
@SpringBootApplication
@RestController
public class Api {

  record Item(
      @NotEmpty String sku,
      @NotNull @Min(1) @Max(1000) Integer quantity,
      @JsonProperty("price_cents") @NotNull @Min(0) @Max(1_000_000) Integer priceCents) {}

  record Order(
      @NotEmpty @Size(max = 64) String customer,
      @NotEmpty @Size(max = 100) List<@NotNull @Valid Item> items) {}

  record Receipt(String customer, int count, @JsonProperty("total_cents") long totalCents) {}

  record Product(String id, String name, @JsonProperty("price_cents") int priceCents) {}

  record TaxedProduct(
      String id,
      String name,
      @JsonProperty("price_cents") int priceCents,
      @JsonProperty("price_with_tax_cents") int priceWithTaxCents) {}

  private final RestClient upstream;

  Api(RestClient.Builder builder, @Value("${FB_UPSTREAM}") String url) {
    this.upstream = builder.baseUrl(url).build();
  }

  public static void main(String[] args) {
    SpringApplication.run(Api.class, args);
  }

  @GetMapping("/health")
  Map<String, String> health() {
    return Map.of("status", "ok");
  }

  @PostMapping("/orders")
  @ResponseStatus(HttpStatus.CREATED)
  Receipt createOrder(@Valid @RequestBody Order order) {
    int count = 0;
    long total = 0;
    for (Item item : order.items()) {
      count += item.quantity();
      total += (long) item.quantity() * item.priceCents();
    }
    return new Receipt(order.customer(), count, total);
  }

  @GetMapping("/products/{id}")
  TaxedProduct readProduct(@PathVariable String id) {
    Product product = upstream.get().uri("/products/{id}", id).retrieve().body(Product.class);
    return new TaxedProduct(
        product.id(), product.name(), product.priceCents(), product.priceCents() * 6 / 5);
  }
}

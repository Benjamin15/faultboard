//! L'API en Rust, avec axum. Serde lit les commandes, reqwest appelle la dépendance.

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    routing::{get, post},
};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use tokio::signal::unix::{SignalKind, signal};

#[derive(Deserialize)]
struct Item {
    sku: String,
    quantity: u32,
    price_cents: u32,
}

#[derive(Deserialize)]
struct Order {
    customer: String,
    items: Vec<Item>,
}

impl Order {
    fn is_valid(&self) -> bool {
        (1..=64).contains(&self.customer.len())
            && (1..=100).contains(&self.items.len())
            && self.items.iter().all(|item| {
                !item.sku.is_empty()
                    && (1..=1000).contains(&item.quantity)
                    && item.price_cents <= 1_000_000
            })
    }
}

#[derive(Serialize)]
struct Receipt {
    customer: String,
    count: u32,
    total_cents: u64,
}

#[derive(Deserialize)]
struct Product {
    id: String,
    name: String,
    price_cents: u32,
}

#[derive(Serialize)]
struct TaxedProduct {
    id: String,
    name: String,
    price_cents: u32,
    price_with_tax_cents: u32,
}

#[derive(Clone)]
struct Upstream {
    url: String,
    client: reqwest::Client,
}

async fn health() -> Json<Value> {
    Json(json!({ "status": "ok" }))
}

async fn create_order(Json(order): Json<Order>) -> Result<(StatusCode, Json<Receipt>), StatusCode> {
    if !order.is_valid() {
        return Err(StatusCode::UNPROCESSABLE_ENTITY);
    }
    let receipt = Receipt {
        count: order.items.iter().map(|item| item.quantity).sum(),
        total_cents: order
            .items
            .iter()
            .map(|item| u64::from(item.quantity) * u64::from(item.price_cents))
            .sum(),
        customer: order.customer,
    };
    Ok((StatusCode::CREATED, Json(receipt)))
}

async fn read_product(
    State(upstream): State<Upstream>,
    Path(id): Path<String>,
) -> Result<Json<TaxedProduct>, StatusCode> {
    let answer = upstream
        .client
        .get(format!("{}/products/{id}", upstream.url))
        .send()
        .await
        .and_then(|answer| answer.error_for_status())
        .map_err(|_| StatusCode::BAD_GATEWAY)?;
    let product: Product = answer.json().await.map_err(|_| StatusCode::BAD_GATEWAY)?;
    Ok(Json(TaxedProduct {
        price_with_tax_cents: product.price_cents * 6 / 5,
        id: product.id,
        name: product.name,
        price_cents: product.price_cents,
    }))
}

#[tokio::main]
async fn main() {
    let upstream = Upstream {
        url: std::env::var("FB_UPSTREAM").expect("FB_UPSTREAM"),
        client: reqwest::Client::new(),
    };
    let app = Router::new()
        .route("/health", get(health))
        .route("/orders", post(create_order))
        .route("/products/{id}", get(read_product))
        .with_state(upstream);
    let listener = tokio::net::TcpListener::bind("0.0.0.0:8000").await.unwrap();
    axum::serve(listener, app)
        .with_graceful_shutdown(async {
            signal(SignalKind::terminate()).unwrap().recv().await;
        })
        .await
        .unwrap();
}

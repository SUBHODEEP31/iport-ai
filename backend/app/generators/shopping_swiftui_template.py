from __future__ import annotations

from app.schemas.app_ir import AppIR


def shopping_template_files(app_ir: AppIR) -> dict[str, str]:
    return {
        "Package.swift": _package(),
        ".github/workflows/ios-build.yml": _github_actions(),
        "ShoppingApp.swift": _shopping_app(),
        "ContentView.swift": _content_view(),
        "README.md": _readme(app_ir),
        "Resources/Assets.md": _assets_notes(),
        "MockData/MockCatalog.swift": _mock_catalog(),
        "Models/Product.swift": _product_model(),
        "Models/User.swift": _user_model(),
        "Models/CartItem.swift": _cart_item_model(),
        "Models/Order.swift": _order_model(),
        "Models/Address.swift": _address_model(),
        "Services/MockProductService.swift": _mock_product_service(),
        "Services/MockAuthService.swift": _mock_auth_service(),
        "Services/MockOrderService.swift": _mock_order_service(),
        "ViewModels/ProductViewModel.swift": _product_view_model(),
        "ViewModels/CartViewModel.swift": _cart_view_model(),
        "ViewModels/AuthViewModel.swift": _auth_view_model(),
        "Views/IPadSidebarRootView.swift": _ipad_root_view(),
        "Views/SplashView.swift": _splash_view(),
        "Views/HomeCustomerView.swift": _home_customer_view(),
        "Views/HomeSellerView.swift": _home_seller_view(),
        "Views/ProductDetailView.swift": _product_detail_view(),
        "Views/CartView.swift": _cart_view(),
        "Views/AddressSelectionView.swift": _address_selection_view(),
        "Views/PaymentMethodView.swift": _payment_method_view(),
        "Views/OrderSuccessView.swift": _order_success_view(),
        "Views/OrdersView.swift": _orders_view(),
        "Views/OrderDetailView.swift": _order_detail_view(),
        "Views/LoginView.swift": _login_view(),
        "Views/SignupView.swift": _signup_view(),
        "Views/OTPVerificationView.swift": _otp_view(),
        "Views/AddProductView.swift": _add_product_view(),
        "Views/ProfileView.swift": _profile_view(),
        "Views/SignOutView.swift": _sign_out_view(),
    }


def _package() -> str:
    return """// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "ShoppingSwiftUIMigration",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [
        .executable(name: "ShoppingSwiftUIMigration", targets: ["ShoppingSwiftUIMigration"])
    ],
    targets: [
        .executableTarget(
            name: "ShoppingSwiftUIMigration",
            path: ".",
            exclude: [
                "README.md",
                "FirebaseMigrationNotes.md",
                "Resources/Assets.md",
                "generated_repo_manifest.json"
            ]
        )
    ]
)
"""


def _github_actions() -> str:
    return """name: iOS Build

on:
  workflow_dispatch:
  push:
    branches: [ main ]

jobs:
  ios-build:
    runs-on: macos-15
    steps:
      - uses: actions/checkout@v4
      - name: Show Xcode
        run: xcodebuild -version
      - name: Build Swift package for iOS simulator
        run: xcodebuild -scheme ShoppingSwiftUIMigration -destination 'platform=iOS Simulator,name=iPhone 16' build
"""


def _shopping_app() -> str:
    return """import SwiftUI

@main
struct ShoppingApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}
"""


def _content_view() -> str:
    return """import SwiftUI

struct ContentView: View {
    @StateObject private var products = ProductViewModel()
    @StateObject private var cart = CartViewModel()
    @StateObject private var auth = AuthViewModel()

    var body: some View {
        IPadSidebarRootView()
            .environmentObject(products)
            .environmentObject(cart)
            .environmentObject(auth)
    }
}

#Preview("Shopping App") {
    ContentView()
}
"""


def _product_model() -> str:
    return """import Foundation

struct Product: Identifiable, Codable, Equatable {
    var productId: String
    var name: String
    var owner: String
    var description: String
    var category: String
    var price: Double
    var mrp: Double
    var availableSizes: [Int]
    var availableColors: [String]
    var images: [String]
    var rating: Double

    var id: String { productId }
    var discountPercent: Int {
        guard mrp > price, mrp > 0 else { return 0 }
        return Int(((mrp - price) / mrp) * 100)
    }
}
"""


def _user_model() -> str:
    return """import Foundation

enum UserType: String, Codable, CaseIterable {
    case customer
    case seller
}

struct User: Identifiable, Codable, Equatable {
    var userId: String
    var name: String
    var mobile: String
    var email: String
    var password: String
    var likes: [String]
    var addresses: [Address]
    var cart: [CartItem]
    var orders: [Order]
    var userType: UserType

    var id: String { userId }
}
"""


def _cart_item_model() -> str:
    return """import Foundation

struct CartItem: Identifiable, Codable, Equatable {
    var itemId: String
    var productId: String
    var ownerId: String
    var quantity: Int
    var color: String
    var size: Int

    var id: String { itemId }
}
"""


def _order_model() -> str:
    return """import Foundation

enum OrderStatus: String, Codable, CaseIterable {
    case confirmed
    case packed
    case shipped
    case delivered
}

struct Order: Identifiable, Codable, Equatable {
    var orderId: String
    var customerId: String
    var items: [CartItem]
    var itemsPrices: [String: Double]
    var deliveryAddress: Address
    var shippingCharges: Double
    var paymentMethod: String
    var orderDate: Date
    var status: OrderStatus

    var id: String { orderId }
    var subtotal: Double {
        items.reduce(0) { total, item in
            total + (itemsPrices[item.productId] ?? 0) * Double(item.quantity)
        }
    }
    var total: Double { subtotal + shippingCharges }
}
"""


def _address_model() -> str:
    return """import Foundation

struct Address: Identifiable, Codable, Equatable {
    var addressId: String
    var firstName: String
    var lastName: String
    var countryISOCode: String
    var streetAddress: String
    var streetAddress2: String
    var city: String
    var state: String
    var zipCode: String
    var phoneNumber: String

    var id: String { addressId }
    var displayName: String { "\\(firstName) \\(lastName)" }
    var summary: String {
        [streetAddress, streetAddress2, city, state, zipCode]
            .filter { !$0.isEmpty }
            .joined(separator: ", ")
    }
}
"""


def _mock_catalog() -> str:
    return """import Foundation

enum MockCatalog {
    static let products: [Product] = [
        Product(productId: "shoe-001", name: "Running Shoes", owner: "seller-1", description: "Breathable everyday running shoes with soft cushioning.", category: "Shoes", price: 2499, mrp: 3999, availableSizes: [7, 8, 9, 10], availableColors: ["Black", "Blue"], images: ["shopping-product"], rating: 4.6),
        Product(productId: "bag-002", name: "Canvas Backpack", owner: "seller-1", description: "Durable backpack with laptop storage and front utility pocket.", category: "Bags", price: 1799, mrp: 2499, availableSizes: [1], availableColors: ["Green", "Tan"], images: ["shopping-home-customer"], rating: 4.3),
        Product(productId: "watch-003", name: "Classic Watch", owner: "seller-2", description: "Minimal watch with stainless case and soft strap.", category: "Accessories", price: 3299, mrp: 4299, availableSizes: [1], availableColors: ["Silver", "Brown"], images: ["shopping-home-seller"], rating: 4.4)
    ]

    static let addresses: [Address] = [
        Address(addressId: "addr-1", firstName: "Aarav", lastName: "Sharma", countryISOCode: "IN", streetAddress: "221 Market Street", streetAddress2: "Apartment 5B", city: "Bengaluru", state: "KA", zipCode: "560001", phoneNumber: "+91 90000 00001"),
        Address(addressId: "addr-2", firstName: "Maya", lastName: "Patel", countryISOCode: "IN", streetAddress: "14 Lake Road", streetAddress2: "", city: "Pune", state: "MH", zipCode: "411001", phoneNumber: "+91 90000 00002")
    ]

    static let user = User(userId: "customer-1", name: "Aarav Sharma", mobile: "+91 90000 00001", email: "aarav@example.com", password: "preview", likes: ["shoe-001"], addresses: addresses, cart: [], orders: [], userType: .customer)
}
"""


def _mock_product_service() -> str:
    return """import Foundation

protocol ProductServing {
    func fetchProducts() -> [Product]
    func fetchProduct(id: String) -> Product?
    func searchProducts(query: String, category: String?) -> [Product]
    func saveProduct(_ product: Product) -> Product
}

struct MockProductService: ProductServing {
    private var products: [Product] = MockCatalog.products

    func fetchProducts() -> [Product] {
        products
    }

    func fetchProduct(id: String) -> Product? {
        products.first { $0.productId == id }
    }

    func searchProducts(query: String, category: String?) -> [Product] {
        products.filter { product in
            let matchesQuery = query.isEmpty || product.name.localizedCaseInsensitiveContains(query) || product.description.localizedCaseInsensitiveContains(query)
            let matchesCategory = category == nil || category == "All" || product.category == category
            return matchesQuery && matchesCategory
        }
    }

    func saveProduct(_ product: Product) -> Product {
        product
    }
}
"""


def _mock_auth_service() -> str:
    return """import Foundation

struct MockAuthService {
    func login(email: String, password: String) -> User {
        var user = MockCatalog.user
        user.email = email.isEmpty ? user.email : email
        return user
    }

    func signup(name: String, phone: String, email: String, userType: UserType) -> User {
        User(userId: UUID().uuidString, name: name, mobile: phone, email: email, password: "preview", likes: [], addresses: MockCatalog.addresses, cart: [], orders: [], userType: userType)
    }

    func verifyOTP(code: String) -> Bool {
        code.count >= 4
    }

    func signOut() -> Bool {
        true
    }
}
"""


def _mock_order_service() -> str:
    return """import Foundation

struct MockOrderService {
    func placeOrder(items: [CartItem], prices: [String: Double], address: Address, paymentMethod: String) -> Order {
        Order(orderId: UUID().uuidString, customerId: "customer-1", items: items, itemsPrices: prices, deliveryAddress: address, shippingCharges: 49, paymentMethod: paymentMethod, orderDate: Date(), status: .confirmed)
    }

    func fetchOrders() -> [Order] {
        [
            placeOrder(items: [CartItem(itemId: "cart-1", productId: "shoe-001", ownerId: "seller-1", quantity: 1, color: "Black", size: 9)], prices: ["shoe-001": 2499], address: MockCatalog.addresses[0], paymentMethod: "UPI")
        ]
    }
}
"""


def _product_view_model() -> str:
    return """import Foundation
import SwiftUI

@MainActor
final class ProductViewModel: ObservableObject {
    @Published var products: [Product]
    @Published var searchText: String = ""
    @Published var selectedCategory: String = "All"
    private let service: ProductServing

    init(service: ProductServing = MockProductService()) {
        self.service = service
        self.products = service.fetchProducts()
    }

    var categories: [String] {
        ["All"] + Array(Set(products.map(\\.category))).sorted()
    }

    var filteredProducts: [Product] {
        service.searchProducts(query: searchText, category: selectedCategory)
    }

    func product(id: String) -> Product? {
        service.fetchProduct(id: id)
    }

    func addProduct(name: String, price: Double, category: String) {
        let product = Product(productId: UUID().uuidString, name: name, owner: "seller-1", description: "Seller supplied product.", category: category, price: price, mrp: price, availableSizes: [1], availableColors: ["Default"], images: [], rating: 0)
        products.append(service.saveProduct(product))
    }
}
"""


def _cart_view_model() -> str:
    return """import Foundation
import SwiftUI

@MainActor
final class CartViewModel: ObservableObject {
    @Published var items: [CartItem] = []
    @Published var selectedAddress: Address = MockCatalog.addresses[0]
    @Published var paymentMethod: String = "UPI"
    @Published var lastOrder: Order?
    private let orderService = MockOrderService()

    func add(product: Product, color: String = "Black", size: Int = 1) {
        if let index = items.firstIndex(where: { $0.productId == product.productId && $0.color == color && $0.size == size }) {
            items[index].quantity += 1
        } else {
            items.append(CartItem(itemId: UUID().uuidString, productId: product.productId, ownerId: product.owner, quantity: 1, color: color, size: size))
        }
    }

    func remove(_ item: CartItem) {
        items.removeAll { $0.id == item.id }
    }

    func updateQuantity(for item: CartItem, quantity: Int) {
        guard let index = items.firstIndex(where: { $0.id == item.id }) else { return }
        items[index].quantity = max(1, quantity)
    }

    func total(products: [Product]) -> Double {
        items.reduce(0) { total, item in
            let price = products.first(where: { $0.productId == item.productId })?.price ?? 0
            return total + price * Double(item.quantity)
        }
    }

    func placeOrder(products: [Product]) {
        let prices = Dictionary(uniqueKeysWithValues: products.map { ($0.productId, $0.price) })
        lastOrder = orderService.placeOrder(items: items, prices: prices, address: selectedAddress, paymentMethod: paymentMethod)
        items.removeAll()
    }
}
"""


def _auth_view_model() -> str:
    return """import Foundation
import SwiftUI

@MainActor
final class AuthViewModel: ObservableObject {
    @Published var currentUser: User? = MockCatalog.user
    @Published var isOTPVerified: Bool = false
    private let service = MockAuthService()

    func login(email: String, password: String) {
        currentUser = service.login(email: email, password: password)
    }

    func signup(name: String, phone: String, email: String, userType: UserType) {
        currentUser = service.signup(name: name, phone: phone, email: email, userType: userType)
    }

    func verify(code: String) {
        isOTPVerified = service.verifyOTP(code: code)
    }

    func signOut() {
        if service.signOut() {
            currentUser = nil
        }
    }
}
"""


def _ipad_root_view() -> str:
    return """import SwiftUI

enum ShoppingDestination: String, CaseIterable, Identifiable {
    case shop = "Shop"
    case seller = "Seller"
    case cart = "Cart"
    case orders = "Orders"
    case profile = "Profile"

    var id: String { rawValue }
}

struct IPadSidebarRootView: View {
    @State private var selection: ShoppingDestination? = .shop

    var body: some View {
        NavigationSplitView {
            List(ShoppingDestination.allCases, selection: $selection) { item in
                Text(item.rawValue)
            }
            .navigationTitle("Shopping")
        } detail: {
            NavigationStack {
                switch selection ?? .shop {
                case .shop:
                    HomeCustomerView()
                case .seller:
                    HomeSellerView()
                case .cart:
                    CartView()
                case .orders:
                    OrdersView()
                case .profile:
                    ProfileView()
                }
            }
        }
    }
}

#Preview("iPad Root") {
    ContentView()
}
"""


def _splash_view() -> str:
    return """import SwiftUI

struct SplashView: View {
    var body: some View {
        VStack(spacing: 18) {
            Image(systemName: "bag.fill")
                .font(.system(size: 58))
                .foregroundStyle(.teal)
            Text("Shopping")
                .font(.largeTitle.bold())
            ProgressView()
        }
        .padding()
    }
}

#Preview("Splash") {
    SplashView()
}
"""


def _home_customer_view() -> str:
    return """import SwiftUI

struct HomeCustomerView: View {
    @EnvironmentObject private var products: ProductViewModel

    var body: some View {
        VStack(spacing: 0) {
            searchAndFilter
            List(products.filteredProducts) { product in
                NavigationLink {
                    ProductDetailView(product: product)
                } label: {
                    ProductRow(product: product)
                }
            }
            .listStyle(.plain)
        }
        .navigationTitle("Home")
    }

    private var searchAndFilter: some View {
        VStack(spacing: 10) {
            TextField("Search products", text: $products.searchText)
                .textFieldStyle(.roundedBorder)
            Picker("Category", selection: $products.selectedCategory) {
                ForEach(products.categories, id: \\.self) { category in
                    Text(category).tag(category)
                }
            }
            .pickerStyle(.segmented)
        }
        .padding()
    }
}

struct ProductRow: View {
    let product: Product

    var body: some View {
        HStack(spacing: 12) {
            RoundedRectangle(cornerRadius: 8)
                .fill(Color.teal.opacity(0.15))
                .frame(width: 64, height: 64)
                .overlay(Image(systemName: "shippingbox.fill").foregroundStyle(.teal))
            VStack(alignment: .leading, spacing: 4) {
                Text(product.name).font(.headline)
                Text(product.category).font(.subheadline).foregroundStyle(.secondary)
                Text(product.price, format: .currency(code: "INR")).font(.subheadline.bold())
            }
        }
        .padding(.vertical, 4)
    }
}

#Preview("Home Customer") {
    ContentView()
}
"""


def _home_seller_view() -> str:
    return """import SwiftUI

struct HomeSellerView: View {
    @EnvironmentObject private var products: ProductViewModel

    var body: some View {
        List {
            Section("Seller Inventory") {
                ForEach(products.products.filter { $0.owner == "seller-1" }) { product in
                    ProductRow(product: product)
                }
            }
            Section {
                NavigationLink {
                    AddProductView()
                } label: {
                    Label("Add Product", systemImage: "plus.circle.fill")
                }
            }
        }
        .navigationTitle("Seller")
    }
}

#Preview("Home Seller") {
    ContentView()
}
"""


def _product_detail_view() -> str:
    return """import SwiftUI

struct ProductDetailView: View {
    @EnvironmentObject private var cart: CartViewModel
    let product: Product
    @State private var selectedColor: String
    @State private var selectedSize: Int

    init(product: Product = MockCatalog.products[0]) {
        self.product = product
        _selectedColor = State(initialValue: product.availableColors.first ?? "Default")
        _selectedSize = State(initialValue: product.availableSizes.first ?? 1)
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                RoundedRectangle(cornerRadius: 12)
                    .fill(Color.teal.opacity(0.15))
                    .frame(height: 260)
                    .overlay(Image(systemName: "photo.on.rectangle.angled").font(.largeTitle).foregroundStyle(.teal))
                Text(product.name).font(.title.bold())
                Text(product.description).foregroundStyle(.secondary)
                Text(product.price, format: .currency(code: "INR")).font(.title3.bold())
                Picker("Color", selection: $selectedColor) {
                    ForEach(product.availableColors, id: \\.self) { Text($0).tag($0) }
                }
                Picker("Size", selection: $selectedSize) {
                    ForEach(product.availableSizes, id: \\.self) { Text("\\($0)").tag($0) }
                }
                Button {
                    cart.add(product: product, color: selectedColor, size: selectedSize)
                } label: {
                    Label("Add To Cart", systemImage: "cart.badge.plus")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
            }
            .padding()
        }
        .navigationTitle("Product")
    }
}

#Preview("Product Detail") {
    ContentView()
}
"""


def _cart_view() -> str:
    return """import SwiftUI

struct CartView: View {
    @EnvironmentObject private var cart: CartViewModel
    @EnvironmentObject private var products: ProductViewModel

    var body: some View {
        List {
            if cart.items.isEmpty {
                ContentUnavailableView("Cart Is Empty", systemImage: "cart")
            } else {
                ForEach(cart.items) { item in
                    cartRow(item)
                }
                Section("Total") {
                    Text(cart.total(products: products.products), format: .currency(code: "INR"))
                }
                NavigationLink("Choose Address") {
                    AddressSelectionView()
                }
            }
        }
        .navigationTitle("Cart")
    }

    private func cartRow(_ item: CartItem) -> some View {
        let product = products.product(id: item.productId)
        return VStack(alignment: .leading, spacing: 8) {
            Text(product?.name ?? item.productId).font(.headline)
            Stepper("Quantity: \\(item.quantity)", value: Binding(
                get: { item.quantity },
                set: { cart.updateQuantity(for: item, quantity: $0) }
            ), in: 1...20)
            Button("Remove", role: .destructive) {
                cart.remove(item)
            }
        }
    }
}

#Preview("Cart") {
    ContentView()
}
"""


def _address_selection_view() -> str:
    return """import SwiftUI

struct AddressSelectionView: View {
    @EnvironmentObject private var cart: CartViewModel

    var body: some View {
        List {
            ForEach(MockCatalog.addresses) { address in
                Button {
                    cart.selectedAddress = address
                } label: {
                    HStack {
                        VStack(alignment: .leading) {
                            Text(address.displayName).font(.headline)
                            Text(address.summary).foregroundStyle(.secondary)
                        }
                        Spacer()
                        if cart.selectedAddress.id == address.id {
                            Image(systemName: "checkmark.circle.fill").foregroundStyle(.teal)
                        }
                    }
                }
            }
            NavigationLink("Choose Payment") {
                PaymentMethodView()
            }
        }
        .navigationTitle("Address")
    }
}

#Preview("Address Selection") {
    ContentView()
}
"""


def _payment_method_view() -> str:
    return """import SwiftUI

struct PaymentMethodView: View {
    @EnvironmentObject private var cart: CartViewModel
    @EnvironmentObject private var products: ProductViewModel
    private let methods = ["UPI", "Card", "Cash On Delivery"]

    var body: some View {
        List {
            ForEach(methods, id: \\.self) { method in
                Button {
                    cart.paymentMethod = method
                } label: {
                    HStack {
                        Text(method)
                        Spacer()
                        if cart.paymentMethod == method {
                            Image(systemName: "checkmark.circle.fill").foregroundStyle(.teal)
                        }
                    }
                }
            }
            Button("Place Order") {
                cart.placeOrder(products: products.products)
            }
            .buttonStyle(.borderedProminent)
            NavigationLink("Order Success") {
                OrderSuccessView()
            }
        }
        .navigationTitle("Payment")
    }
}

#Preview("Payment Method") {
    ContentView()
}
"""


def _order_success_view() -> str:
    return """import SwiftUI

struct OrderSuccessView: View {
    @EnvironmentObject private var cart: CartViewModel

    var body: some View {
        VStack(spacing: 18) {
            Image(systemName: "checkmark.seal.fill")
                .font(.system(size: 64))
                .foregroundStyle(.teal)
            Text("Order Placed").font(.title.bold())
            Text(cart.lastOrder?.orderId ?? "Preview order")
                .foregroundStyle(.secondary)
            NavigationLink("View Orders") {
                OrdersView()
            }
            .buttonStyle(.borderedProminent)
        }
        .padding()
    }
}

#Preview("Order Success") {
    ContentView()
}
"""


def _orders_view() -> str:
    return """import SwiftUI

struct OrdersView: View {
    private let orders = MockOrderService().fetchOrders()

    var body: some View {
        List(orders) { order in
            NavigationLink {
                OrderDetailView(order: order)
            } label: {
                VStack(alignment: .leading) {
                    Text(order.orderId).font(.headline)
                    Text(order.status.rawValue.capitalized).foregroundStyle(.secondary)
                    Text(order.total, format: .currency(code: "INR"))
                }
            }
        }
        .navigationTitle("Orders")
    }
}

#Preview("Orders") {
    ContentView()
}
"""


def _order_detail_view() -> str:
    return """import SwiftUI

struct OrderDetailView: View {
    let order: Order

    init(order: Order = MockOrderService().fetchOrders()[0]) {
        self.order = order
    }

    var body: some View {
        List {
            Section("Delivery") {
                Text(order.deliveryAddress.displayName)
                Text(order.deliveryAddress.summary)
            }
            Section("Items") {
                ForEach(order.items) { item in
                    Text("\\(item.productId) x \\(item.quantity)")
                }
            }
            Section("Payment") {
                Text(order.paymentMethod)
                Text(order.total, format: .currency(code: "INR"))
            }
        }
        .navigationTitle("Order Detail")
    }
}

#Preview("Order Detail") {
    OrderDetailView()
}
"""


def _login_view() -> str:
    return """import SwiftUI

struct LoginView: View {
    @EnvironmentObject private var auth: AuthViewModel
    @State private var email = "aarav@example.com"
    @State private var password = "preview"

    var body: some View {
        Form {
            TextField("Email", text: $email)
                .textInputAutocapitalization(.never)
            SecureField("Password", text: $password)
            Button("Login") {
                auth.login(email: email, password: password)
            }
            NavigationLink("Verify OTP") {
                OTPVerificationView()
            }
        }
        .navigationTitle("Login")
    }
}

#Preview("Login") {
    ContentView()
}
"""


def _signup_view() -> str:
    return """import SwiftUI

struct SignupView: View {
    @EnvironmentObject private var auth: AuthViewModel
    @State private var name = "Aarav Sharma"
    @State private var phone = "+91 90000 00001"
    @State private var email = "aarav@example.com"
    @State private var userType: UserType = .customer

    var body: some View {
        Form {
            TextField("Name", text: $name)
            TextField("Phone", text: $phone)
            TextField("Email", text: $email)
            Picker("Account Type", selection: $userType) {
                ForEach(UserType.allCases, id: \\.self) { type in
                    Text(type.rawValue.capitalized).tag(type)
                }
            }
            Button("Signup") {
                auth.signup(name: name, phone: phone, email: email, userType: userType)
            }
            NavigationLink("Verify OTP") {
                OTPVerificationView()
            }
        }
        .navigationTitle("Signup")
    }
}

#Preview("Signup") {
    ContentView()
}
"""


def _otp_view() -> str:
    return """import SwiftUI

struct OTPVerificationView: View {
    @EnvironmentObject private var auth: AuthViewModel
    @State private var code = "123456"

    var body: some View {
        Form {
            TextField("OTP Code", text: $code)
                .keyboardType(.numberPad)
            Button("Verify") {
                auth.verify(code: code)
            }
            if auth.isOTPVerified {
                Label("Verified", systemImage: "checkmark.circle.fill")
                    .foregroundStyle(.teal)
            }
        }
        .navigationTitle("OTP")
    }
}

#Preview("OTP") {
    ContentView()
}
"""


def _add_product_view() -> str:
    return """import SwiftUI

struct AddProductView: View {
    @EnvironmentObject private var products: ProductViewModel
    @State private var name = "Trail Sneakers"
    @State private var category = "Shoes"
    @State private var price = 1999.0

    var body: some View {
        Form {
            TextField("Product Name", text: $name)
            TextField("Category", text: $category)
            TextField("Price", value: $price, format: .number)
                .keyboardType(.decimalPad)
            Button("Save Product") {
                products.addProduct(name: name, price: price, category: category)
            }
        }
        .navigationTitle("Add Product")
    }
}

#Preview("Add Product") {
    ContentView()
}
"""


def _profile_view() -> str:
    return """import SwiftUI

struct ProfileView: View {
    @EnvironmentObject private var auth: AuthViewModel

    var body: some View {
        List {
            if let user = auth.currentUser {
                Section("Profile") {
                    Text(user.name)
                    Text(user.email)
                    Text(user.mobile)
                    Text(user.userType.rawValue.capitalized)
                }
            }
            Section {
                NavigationLink("Login") { LoginView() }
                NavigationLink("Signup") { SignupView() }
                NavigationLink("Sign Out") { SignOutView() }
            }
        }
        .navigationTitle("Profile")
    }
}

#Preview("Profile") {
    ContentView()
}
"""


def _sign_out_view() -> str:
    return """import SwiftUI

struct SignOutView: View {
    @EnvironmentObject private var auth: AuthViewModel

    var body: some View {
        VStack(spacing: 16) {
            Image(systemName: "rectangle.portrait.and.arrow.right")
                .font(.system(size: 48))
                .foregroundStyle(.secondary)
            Text("Sign Out")
                .font(.title.bold())
            Button("Confirm Sign Out", role: .destructive) {
                auth.signOut()
            }
            .buttonStyle(.borderedProminent)
        }
        .padding()
    }
}

#Preview("Sign Out") {
    ContentView()
}
"""


def _readme(app_ir: AppIR) -> str:
    screen_count = len([screen for screen in app_ir.screens if screen.role == "screen"])
    return f"""# Shopping SwiftUI Migration

This generated project is a mock-first SwiftUI/iPadOS migration scaffold for the Android shopping repository.

## Status

- Generated screens detected from Android evidence: {screen_count}
- Backend mode: local mock services first
- Real Firebase wiring: documented in `FirebaseMigrationNotes.md`
- Build status: see `BUILD_VERIFICATION.md`

## Run In Xcode

Open this folder as a Swift package in Xcode on macOS, choose an iOS Simulator destination, and build the `ShoppingSwiftUIMigration` scheme. On Windows/Linux the generator reports `PREVIEW_ONLY` because Xcode is unavailable.
"""


def _assets_notes() -> str:
    return """# Assets Notes

Android drawables, mipmaps, and README screenshots were inventoried for migration. Add production iOS assets to an Xcode asset catalog and replace SF Symbol preview blocks where exact product imagery is required.
"""

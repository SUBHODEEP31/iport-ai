import SwiftUI
import Foundation

struct User: Codable {
    let id: String
    let name: String
}

struct LoginView: View {
    @State private var email = ""

    var body: some View {
        NavigationStack {
            Form {
                TextField("Email", text: $email)
                Button("Sign in") {}
            }
        }
    }
}

final class APIService {
    func users() async throws -> Data {
        try await URLSession.shared.data(from: URL(string: "https://api.example.com/users")!).0
    }
}


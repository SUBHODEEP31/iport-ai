import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

class LoginPage extends StatelessWidget {
  const LoginPage({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Login')),
      body: Column(children: [
        const TextField(),
        ElevatedButton(onPressed: () {}, child: const Text('Sign in')),
      ]),
    );
  }
}

class User {
  final String id;
  final String name;
  User(this.id, this.name);
}

Future<void> loadUsers() async {
  await http.get(Uri.parse('https://api.example.com/users'));
}

void main() => runApp(const MaterialApp(routes: {'/login': (_) => LoginPage()}));


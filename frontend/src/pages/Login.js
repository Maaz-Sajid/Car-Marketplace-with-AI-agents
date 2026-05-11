import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { login } from "../api";

function LoginPage() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "" });
  const [message, setMessage] = useState("");

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setMessage("");
    try {
      const data = await login(form);
      localStorage.setItem("car_marketplace_token", data.access_token);
      localStorage.setItem("car_marketplace_user", JSON.stringify(data.user));
      navigate("/dashboard");
    } catch (error) {
      setMessage(error.response?.data?.detail || "Login failed. Please try again.");
    }
  };

  return (
    <div className="page-container">
      <div className="auth-card">
        <h2>Login</h2>
        <form onSubmit={handleSubmit}>
          <label>Email</label>
          <input name="email" type="email" value={form.email} onChange={handleChange} required />
          <label>Password</label>
          <input name="password" type="password" value={form.password} onChange={handleChange} required />
          <button type="submit">Login</button>
          {message && <div className="alert">{message}</div>}
        </form>
        <p>
          New to the marketplace? <Link to="/signup">Signup</Link>
        </p>
      </div>
    </div>
  );
}

export default LoginPage;

import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { signup } from "../api";

function SignupPage() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", phone: "", password: "" });
  const [message, setMessage] = useState("");

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setMessage("");
    try {
      const data = await signup(form);
      localStorage.setItem("car_marketplace_token", data.access_token);
      localStorage.setItem("car_marketplace_user", JSON.stringify(data.user));
      navigate("/dashboard");
    } catch (error) {
      setMessage(error.response?.data?.detail || "Signup failed. Please check your data.");
    }
  };

  return (
    <div className="page-container">
      <div className="auth-card">
        <h2>Signup</h2>
        <form onSubmit={handleSubmit}>
          <label>Name</label>
          <input name="name" value={form.name} onChange={handleChange} required />
          <label>Email</label>
          <input name="email" type="email" value={form.email} onChange={handleChange} required />
          <label>Phone</label>
          <input name="phone" value={form.phone} onChange={handleChange} placeholder="03XXXXXXXXX" required />
          <label>Password</label>
          <input name="password" type="password" value={form.password} onChange={handleChange} required />
          <button type="submit">Create Account</button>
          {message && <div className="alert">{message}</div>}
        </form>
        <p>
          Already have an account? <Link to="/login">Login</Link>
        </p>
      </div>
    </div>
  );
}

export default SignupPage;

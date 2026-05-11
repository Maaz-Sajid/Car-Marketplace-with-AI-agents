import axios from "axios";

const BASE_URL = process.env.REACT_APP_API_URL || "http://localhost:8000";
const api = axios.create({ 
  baseURL: BASE_URL,
  timeout: 10000 
});

// Add response interceptor to help debug CORS issues
api.interceptors.response.use(
  response => response,
  error => {
    if (error.message === 'Network Error' && !error.response) {
      console.error('Network/CORS Error: Cannot reach backend at', BASE_URL);
    }
    return Promise.reject(error);
  }
);

export const healthCheck = () => api.get("/health").then((res) => res.data);
export const signup = (payload) => api.post("/signup", payload).then((res) => res.data);
export const login = (payload) => api.post("/login", payload).then((res) => res.data);
export const getListings = () => api.get("/listings").then((res) => res.data);
export const addListing = (payload, token) =>
  api.post("/add-listing", payload, { headers: { Authorization: `Bearer ${token}` } }).then((res) => res.data);
export const fraudCheck = (payload) => api.post("/fraud-check", payload).then((res) => res.data);
export const recommend = (payload) => api.post("/recommend", payload).then((res) => res.data);
export const priceSuggest = (payload) => api.post("/price-suggest", payload).then((res) => res.data);
export const getMyListings = (token) => api.get("/my-listings", { headers: { Authorization: `Bearer ${token}` } }).then((res) => res.data);
export const updateListing = (listing_id, payload, token) => api.put(`/update-listing/${listing_id}`, payload, { headers: { Authorization: `Bearer ${token}` } }).then((res) => res.data);
export const deleteListing = (listing_id, token) => api.delete(`/delete-listing/${listing_id}`, { headers: { Authorization: `Bearer ${token}` } }).then((res) => res.data);
export const getCarMakes = () => api.get("/car-makes").then((res) => res.data);
export const getCarModels = (make) => api.get("/car-models", { params: { make } }).then((res) => res.data);

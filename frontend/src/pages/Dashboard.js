import React, { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import ListingCard from "../components/ListingCard";
import { addListing, getListings, getMyListings, updateListing, deleteListing, fraudCheck, recommend, priceSuggest, healthCheck } from "../api";

const initialForm = {
  company: "",
  model: "",
  variant: "",
  year: 2020,
  mileage: 0,
  fuel_type: "Petrol",
  transmission: "Manual",
  engine_capacity: "",
  color: "",
  condition: "Good",
  registered_city: "",
  price: 0,
  description: "",
};

function DashboardPage() {
  const navigate = useNavigate();
  const [user, setUser] = useState(null);
  const [token, setToken] = useState("");
  const [listings, setListings] = useState([]);
  const [filteredListings, setFilteredListings] = useState([]);
  const [myListings, setMyListings] = useState([]);
  const [editingListingId, setEditingListingId] = useState(null);
  const [form, setForm] = useState(initialForm);
  const [message, setMessage] = useState("");
  const [messageType, setMessageType] = useState(""); // "error", "warning", "success"
  const [searchTerm, setSearchTerm] = useState("");
  const [filterCondition, setFilterCondition] = useState("");
  const [filterFuelType, setFilterFuelType] = useState("");
  const [filterTransmission, setFilterTransmission] = useState("");
  const [insights, setInsights] = useState({
    listingId: null,
    title: "",
    fraud: null,
    recommendations: [],
    price: null,
  });

  useEffect(() => {
    const storedUser = localStorage.getItem("car_marketplace_user");
    const storedToken = localStorage.getItem("car_marketplace_token");
    if (!storedToken || !storedUser) {
      navigate("/login");
      return;
    }
    setUser(JSON.parse(storedUser));
    setToken(storedToken);
    
    // Check backend health first
    healthCheck()
      .then(() => {
        console.log("Backend is healthy");
        fetchListings();
        fetchMyListings();
      })
      .catch((error) => {
        console.error("Backend health check failed:", error);
        setMessageType("error");
        setMessage("Cannot connect to backend. Please ensure the backend server is running at http://localhost:8000");
      });
  }, [navigate]);

  // Filter listings based on search and filters
  useEffect(() => {
    let filtered = listings;

    // Search filter
    if (searchTerm) {
      const term = searchTerm.toLowerCase();
      filtered = filtered.filter(listing =>
        listing.company.toLowerCase().includes(term) ||
        listing.model.toLowerCase().includes(term) ||
        listing.variant.toLowerCase().includes(term) ||
        listing.description.toLowerCase().includes(term) ||
        listing.seller_name.toLowerCase().includes(term)
      );
    }

    // Condition filter
    if (filterCondition) {
      filtered = filtered.filter(listing => listing.condition === filterCondition);
    }

    // Fuel type filter
    if (filterFuelType) {
      filtered = filtered.filter(listing => listing.fuel_type === filterFuelType);
    }

    // Transmission filter
    if (filterTransmission) {
      filtered = filtered.filter(listing => listing.transmission === filterTransmission);
    }

    setFilteredListings(filtered);
  }, [listings, searchTerm, filterCondition, filterFuelType, filterTransmission]);

  const fetchListings = async () => {
    try {
      const data = await getListings();
      // Sort by posted_at descending (latest first)
      const sortedListings = (data.listings || []).sort((a, b) => {
        const dateA = new Date(a.posted_at || 0);
        const dateB = new Date(b.posted_at || 0);
        return dateB - dateA;
      });
      setListings(sortedListings);
    } catch (error) {
      setMessageType("error");
      setMessage("Unable to load listings at this time.");
    }
  };

  const fetchMyListings = async () => {
    if (!token) {
      return;
    }
    try {
      const data = await getMyListings(token);
      setMyListings((data.listings || []).sort((a, b) => {
        const dateA = new Date(a.posted_at || 0);
        const dateB = new Date(b.posted_at || 0);
        return dateB - dateA;
      }));
    } catch (error) {
      console.error("Unable to load user listings:", error);
    }
  };

  const handleChange = (e) => {
    const value = e.target.type === "number" ? Number(e.target.value) : e.target.value;
    setForm({ ...form, [e.target.name]: value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setMessage("");
    setMessageType("");
    try {
      let data;
      if (editingListingId) {
        data = await updateListing(editingListingId, form, token);
      } else {
        data = await addListing(form, token);
      }

      if (data.warning) {
        setMessageType("warning");
        setMessage(`⚠️ FRAUD DETECTED: ${data.warning}\n\nFraud Score: ${data.fraud_score}/100\n\nReasons:\n${data.fraud_reasons.map((r, i) => `${i + 1}. ${r}`).join('\n')}`);
      } else {
        setMessageType("success");
        setMessage(editingListingId ? "✓ Listing updated successfully." : "✓ Listing added successfully.");
      }

      setForm(initialForm);
      setEditingListingId(null);
      fetchListings();
      fetchMyListings();
    } catch (error) {
      setMessageType("error");
      setMessage(error.response?.data?.detail || error.response?.data?.warning || "Unable to submit listing.");
      fetchListings();
      fetchMyListings();
    }
  };

  const handleEdit = (listing) => {
    setEditingListingId(listing.listing_id);
    setForm({
      company: listing.company || "",
      model: listing.model || "",
      variant: listing.variant || "",
      year: listing.year || 2020,
      mileage: listing.mileage || 0,
      fuel_type: listing.fuel_type || "Petrol",
      transmission: listing.transmission || "Manual",
      engine_capacity: listing.engine_capacity || "",
      color: listing.color || "",
      condition: listing.condition || "Good",
      registered_city: listing.registered_city || "",
      price: listing.price || 0,
      description: listing.description || "",
    });
    setMessage("");
    setMessageType("");
  };

  const handleCancelEdit = () => {
    setEditingListingId(null);
    setForm(initialForm);
    setMessage("");
    setMessageType("");
  };

  const handleDelete = async (listingId) => {
    try {
      await deleteListing(listingId, token);
      setMessageType("success");
      setMessage("✓ Listing deleted successfully.");
      fetchListings();
      fetchMyListings();
    } catch (error) {
      setMessageType("error");
      setMessage(error.response?.data?.detail || "Unable to delete listing.");
    }
  };

  const handleFraud = async (listingId) => {
    try {
      const result = await fraudCheck({ listing_id: listingId });
      return result;
    } catch (error) {
      setMessageType("error");
      setMessage("Unable to check fraud for this listing.");
      throw error;
    }
  };

  const handleRecommend = async (listingId) => {
    try {
      const result = await recommend({ listing_id: listingId });
      return result;
    } catch (error) {
      setMessageType("error");
      setMessage("Unable to find similar cars.");
      throw error;
    }
  };

  const handlePrice = async (listingId) => {
    try {
      const result = await priceSuggest({ listing_id: listingId });
      return result;
    } catch (error) {
      setMessageType("error");
      setMessage("Unable to get price insights.");
      throw error;
    }
  };

  const handleLogout = () => {
    localStorage.removeItem("car_marketplace_token");
    localStorage.removeItem("car_marketplace_user");
    navigate("/login");
  };

  return (
    <div className="page-container dashboard-page">
      <header className="dashboard-header">
        <div>
          <h1>Car Marketplace</h1>
          <p>Welcome back, {user?.name}</p>
        </div>
        <button className="logout-button" onClick={handleLogout}>Logout</button>
      </header>
      <section className="dashboard-grid">
        <div className="form-panel">
          <h2>Post a Car Listing</h2>
          <form onSubmit={handleSubmit}>
            <label>Company</label>
            <input name="company" value={form.company} onChange={handleChange} placeholder="e.g. Toyota" required />
            <label>Model</label>
            <input name="model" value={form.model} onChange={handleChange} placeholder="e.g. Corolla" required />
            <label>Variant</label>
            <input name="variant" value={form.variant} onChange={handleChange} placeholder="e.g. GLi" />
            <label>Year</label>
            <input name="year" type="number" value={form.year} onChange={handleChange} min="1990" max="2030" required />
            <label>Mileage</label>
            <input name="mileage" type="number" value={form.mileage} onChange={handleChange} min="0" required />
            <label>Fuel Type</label>
            <select name="fuel_type" value={form.fuel_type} onChange={handleChange} required>
              <option>Petrol</option>
              <option>Diesel</option>
              <option>Hybrid</option>
              <option>Electric</option>
            </select>
            <label>Transmission</label>
            <select name="transmission" value={form.transmission} onChange={handleChange} required>
              <option>Manual</option>
              <option>Automatic</option>
            </select>
            <label>Engine Capacity</label>
            <input name="engine_capacity" value={form.engine_capacity} onChange={handleChange} placeholder="e.g. 2000cc" />
            <label>Color</label>
            <input name="color" value={form.color} onChange={handleChange} />
            <label>Condition</label>
            <select name="condition" value={form.condition} onChange={handleChange} required>
              <option>New</option>
              <option>Excellent</option>
              <option>Good</option>
              <option>Fair</option>
              <option>Poor</option>
            </select>
            <label>Registered City</label>
            <input name="registered_city" value={form.registered_city} onChange={handleChange} />
            <label>Price</label>
            <input name="price" type="number" value={form.price} onChange={handleChange} min="1" required />
            <label>Description</label>
            <textarea name="description" value={form.description} onChange={handleChange} rows="4" />
            <button type="submit">{editingListingId ? "Update Listing" : "Submit Listing"}</button>
            {editingListingId && (
              <button type="button" className="secondary-button" onClick={handleCancelEdit}>
                Cancel Edit
              </button>
            )}
            {message && <div className={`alert ${messageType}`}>{message}</div>}
          </form>
        </div>
        <div className="listings-panel">
          <h2>Available Listings</h2>
          
          {/* Search and Filter Section */}
          <div className="search-filter-section">
            <div className="search-bar">
              <input
                type="text"
                placeholder="Search cars by company, model, seller..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>
            <div className="filters">
              <select value={filterCondition} onChange={(e) => setFilterCondition(e.target.value)}>
                <option value="">All Conditions</option>
                <option value="New">New</option>
                <option value="Excellent">Excellent</option>
                <option value="Good">Good</option>
                <option value="Fair">Fair</option>
                <option value="Poor">Poor</option>
              </select>
              <select value={filterFuelType} onChange={(e) => setFilterFuelType(e.target.value)}>
                <option value="">All Fuel Types</option>
                <option value="Petrol">Petrol</option>
                <option value="Diesel">Diesel</option>
                <option value="Hybrid">Hybrid</option>
                <option value="Electric">Electric</option>
              </select>
              <select value={filterTransmission} onChange={(e) => setFilterTransmission(e.target.value)}>
                <option value="">All Transmissions</option>
                <option value="Manual">Manual</option>
                <option value="Automatic">Automatic</option>
              </select>
              <button 
                className="clear-filters" 
                onClick={() => {
                  setSearchTerm("");
                  setFilterCondition("");
                  setFilterFuelType("");
                  setFilterTransmission("");
                }}
              >
                Clear Filters
              </button>
            </div>
          </div>

          <div className="my-listings-section">
            <h3>My Listings</h3>
            {myListings.length === 0 ? (
              <p>You have not posted any listings yet.</p>
            ) : (
              <div className="my-listings-grid">
                {myListings.map((listing) => (
                  <ListingCard
                    key={listing.listing_id}
                    listing={listing}
                    onFraud={handleFraud}
                    onRecommend={handleRecommend}
                    onPrice={handlePrice}
                    allowManage
                    onEdit={handleEdit}
                    onDelete={handleDelete}
                  />
                ))}
              </div>
            )}
          </div>
          
          <div className="listings-grid">
            {filteredListings.length === 0 && listings.length > 0 && (
              <p>No listings match your search criteria.</p>
            )}
            {filteredListings.length === 0 && listings.length === 0 && (
              <p>No active listings yet.</p>
            )}
            {filteredListings.map((listing) => (
              <ListingCard
                key={listing.listing_id}
                listing={listing}
                onFraud={handleFraud}
                onRecommend={handleRecommend}
                onPrice={handlePrice}
              />
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}

export default DashboardPage;

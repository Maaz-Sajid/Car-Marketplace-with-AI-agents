import React, { useState } from "react";

function ListingCard({ listing, onFraud, onRecommend, onPrice, allowManage = false, onEdit, onDelete }) {
  const [expanded, setExpanded] = useState(false);
  const [insights, setInsights] = useState({
    fraud: null,
    recommendations: [],
    price: null,
  });
  const [loading, setLoading] = useState({
    fraud: false,
    recommend: false,
    price: false,
  });

  const handleFraud = async () => {
    setLoading(prev => ({ ...prev, fraud: true }));
    try {
      const result = await onFraud(listing.listing_id);
      setInsights(prev => ({ ...prev, fraud: result }));
      setExpanded(true);
    } catch (error) {
      console.error("Fraud check failed:", error);
    } finally {
      setLoading(prev => ({ ...prev, fraud: false }));
    }
  };

  const handleRecommend = async () => {
    setLoading(prev => ({ ...prev, recommend: true }));
    try {
      const result = await onRecommend(listing.listing_id);
      setInsights(prev => ({ ...prev, recommendations: result.recommendations || [] }));
      setExpanded(true);
    } catch (error) {
      console.error("Recommendation failed:", error);
    } finally {
      setLoading(prev => ({ ...prev, recommend: false }));
    }
  };

  const handlePrice = async () => {
    setLoading(prev => ({ ...prev, price: true }));
    try {
      const result = await onPrice(listing.listing_id);
      setInsights(prev => ({ ...prev, price: result }));
      setExpanded(true);
    } catch (error) {
      console.error("Price suggestion failed:", error);
    } finally {
      setLoading(prev => ({ ...prev, price: false }));
    }
  };

  return (
    <div className={`listing-card ${expanded ? 'expanded' : ''}`}>
      <div className="listing-image" style={{ backgroundImage: `url(${listing.image_url})` }} />
      <div className="listing-body">
        <h3>{listing.company} {listing.model} ({listing.year})</h3>
        <div className="listing-meta">
          <span><strong>Price:</strong> ${listing.price}</span>
          <span><strong>Mileage:</strong> {listing.mileage}</span>
          <span><strong>Fuel:</strong> {listing.fuel_type}</span>
          <span><strong>Transmission:</strong> {listing.transmission}</span>
          {listing.engine_capacity && <span><strong>Engine:</strong> {listing.engine_capacity}</span>}
          {listing.color && <span><strong>Color:</strong> {listing.color}</span>}
          <span><strong>Condition:</strong> {listing.condition}</span>
          {listing.registered_city && <span><strong>City:</strong> {listing.registered_city}</span>}
        </div>
        <p>{listing.description || "No description provided."}</p>
        <div className="seller-block">
          <strong>Seller</strong>
          <p>{listing.seller_name}</p>
          <p>{listing.seller_email}</p>
          <p>{listing.seller_phone}</p>
        </div>
        <div className="listing-actions">
          <button onClick={handleFraud} disabled={loading.fraud}>
            {loading.fraud ? 'Checking...' : 'Check Fraud'}
          </button>
          <button onClick={handlePrice} disabled={loading.price}>
            {loading.price ? 'Loading...' : 'Price Insight'}
          </button>
          <button onClick={handleRecommend} disabled={loading.recommend}>
            {loading.recommend ? 'Finding...' : 'Similar Cars'}
          </button>
          {allowManage && onEdit && (
            <button className="edit-button" onClick={() => onEdit(listing)}>
              Edit
            </button>
          )}
          {allowManage && onDelete && (
            <button className="delete-button" onClick={() => onDelete(listing.listing_id)}>
              Delete
            </button>
          )}
        </div>
        
        {expanded && (
          <div className="listing-insights">
            {insights.fraud && (
              <div className="insight-card">
                <h4>Fraud Assessment</h4>
                <p><strong>Score:</strong> {insights.fraud.fraud_score}</p>
                <ul>
                  {insights.fraud.fraud_reasons.map((reason, index) => (
                    <li key={index}>{reason}</li>
                  ))}
                </ul>
              </div>
            )}
            {insights.recommendations.length > 0 && (
              <div className="insight-card">
                <h4>Similar Listings</h4>
                <ul>
                  {insights.recommendations.map((item) => (
                    <li key={item.listing_id}>{item.company} {item.model} {item.year} — ${item.price}</li>
                  ))}
                </ul>
              </div>
            )}
            {insights.price && (
              <div className="insight-card">
                <h4>Price Intelligence</h4>
                <p><strong>Market average:</strong> ${insights.price.market_average}</p>
                <p><strong>Suggested bid:</strong> ${insights.price.suggested_bid}</p>
                <p>{insights.price.reason}</p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default ListingCard;

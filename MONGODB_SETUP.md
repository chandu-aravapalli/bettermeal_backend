### Food Logs Collection (Timeseries)
Stores user food logs with references to cached foods:

```javascript
{
  "_id": ObjectId,
  "user_id": "String",           // Firebase user ID
  "food_id": "String",           // Reference to food document
  "quantity": 100.0,             // Quantity consumed
  "unit": "g",                   // Unit of measurement
  "meal_type": "breakfast",      // breakfast, lunch, dinner, snack
  "timestamp": "Date",           // When food was consumed
  "created_at": "Date"
}
``` 
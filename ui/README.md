# Connecting a model to the interface

The interface asks one address for wealth values: `GET api/wealth`. Any backend that answers in this format works.
Nothing in the design has to change.

```json
{
  "model": "CNN, version 1",
  "values": {
    "NPL.001.001.001": 0.42,
    "NPL.001.001.002": -0.86,
    "NPL.001.001.003": null
  }
}
```

| Part | Meaning |
|---|---|
| `values` | One number per municipality. Higher is wealthier, 0 is the national average. `null` or a missing code shows as "No value". |
| code | The `adm3_pcode` of the OCHA borders. To get all 753 codes, open **All places** and choose **Download table**. |
| `model` | Optional. This name is shown on the map. |

The interface works out districts and provinces itself, as the mean of their municipalities weighted by number of homes.
Send values for municipalities only.

## Three ways to connect

**1. You have a table of predictions.** No code is needed:

```
python ui/server.py predictions.csv --id adm3_pcode --value cnn --name "CNN, version 1"
```

Open http://localhost:8000.

**2. You have a model in Python.** Replace the body of `wealth()` in `server.py`.

**3. You have your own backend.** Give it one route, for example with FastAPI:

```python
@app.get("/api/wealth")
def wealth():
    return {"model": "CNN, version 1", "values": predictions}      # {code: number or None}
```

If the backend runs on another address, set `WEALTH_URL` at the top of `connect.js`, and let the backend allow requests
from the interface's address (CORS).

Predict once, save the result and send the saved values. Predicting all map tiles takes too long for a page load; the
interface stops waiting after 30 seconds.

## What the interface shows

| Answer | On the map |
|---|---|
| No server, or 404 from the same server | Made-up values, marked "Sample values" |
| Correct answer | The estimates and the model name |
| Unknown code, text instead of a number, `NaN`, server error, no connection | "Estimates not available", the reason, and a "Try again" button. Never sample values. |

## Files

| File | Content |
|---|---|
| `connect.js` | The connection. `node ui/connect.test.js` tests it |
| `server.py` | Small server for the interface and a model, for use on one computer |
| `data.js`, `img/` | Borders, real measures and three example pictures. Not on GitHub: make them with `python src/build_ui_data.py`, and include them when you pass this folder on |
| `text.js` | All words, English and Nepali |
| `app.js`, `style.css`, `index.html` | The interface |

The accuracy scores on the "How it works" page belong to the project's main CNN. If you connect another model, change
them in `drawMethod()` in `app.js`.

# Water Refilling Management System — customer portal edition
IS 108 · BSIS - 3C

This application starts with a completely empty SQLite database. It does not ship with sample transactions, customers, inventory, prices, or preset accounts. Enter real records only when authorized to do so. The software is a local application; production deployment and security review have not been completed.

## Windows setup
1. Install Python 3.11 or 3.12 from https://www.python.org/downloads/ and enable Add Python to PATH.
2. Extract this ZIP into a new folder. If upgrading the existing clean-data edition, follow the migration instructions below BEFORE opening the new application.
3. Double-click START_WINDOWS.bat. Internet is required for the initial dependency installation.
4. Open http://localhost:8501 if the browser does not open automatically.
5. Create your own administrator username and password (10 characters minimum). No default account exists.
6. Log in, open Inventory and add actual product types, unit prices, opening stock quantities and thresholds.
7. Open Customers & Orders, register customers and save orders. Orders automatically deduct filled stock. Use Deliveries to update schedules and statuses, and Reports to export CSV reports.
8. Under Account Settings, create staff accounts or change your own password. Only administrators may create staff users or manually adjust inventory.
9. Sign out and select Customer registration or Customer login. Customers can place orders, track their own delivery and payment status, and edit their own profile.

## Upgrade from the existing clean-data edition (keep all records)
1. Stop the old Streamlit app using Ctrl+C in its terminal and close it. Close any other copies of the app using the same database.
2. Locate `water_refilling.db` in the old folder (beside `app.py`). Make a separate backup copy in a secure location. If you used the WATER_DB environment variable, locate and back up that file instead.
3. Extract this ZIP into a different folder, not over the old installation. Copy the old `water_refilling.db` into the new `Water_Refilling_Streamlit` folder beside the new `app.py`. Do not move or delete the original. Do not overwrite a database that already contains new records.
4. Run the new `START_WINDOWS.bat`. The application adds the customer accounts table and a delivery address column automatically, preserving the old records. Existing admin/staff passwords still work. Existing delivery addresses are initialized from the saved customer address at the time of upgrade; historical addresses not previously recorded cannot be reconstructed.
5. Log in using your previous admin account and verify your customers, orders, inventory and reports before using the new copy. Use only one installation for new orders; the separate databases do not synchronize. If the initial administrator setup appears despite an existing account, stop and check that the correct database was copied.

## Customer portal
- New customers select **Customer registration** on the login screen, provide their name, contact number, optional delivery address, username and password, then choose **Customer login**.
- For customers already in your old records, sign in as administrator, go to **Account Settings → Customer portal accounts**, choose the existing customer and create a linked login after verifying their identity. They can then see their existing order history. Self-registration creates a new record, so do not use it to claim an existing account.
- **Place Order:** select an in-stock product, quantity, and Pickup or Delivery. Delivery requires a saved address and preferred schedule. Product prices come from inventory; stock is deducted only when the transaction succeeds. Orders start Unpaid and delivery orders start Pending. Staff see them in the existing Customers & Orders and Deliveries screens.
- **My Orders:** shows only the signed-in customer's orders, payment and delivery status. Pickup readiness, cancellation requests and online payments are not automated. Staff confirm delivery schedules and record payment. No separate delivery fee is calculated.
- **My Profile:** update name, phone, address and password. Address changes affect future delivery orders only.
- The portal remains local to the computer. It does not automatically publish a customer website or provide remote access from phones. Do not expose it to the internet without professional security, authentication, privacy and deployment review.

## Manual launch
```
python -m venv .venv
```
Activate the virtual environment (Windows: `.venv\Scripts\activate`; macOS/Linux: `source .venv/bin/activate`), then run:
```
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Data storage and backups
The application creates `water_refilling.db` beside `app.py`. Records persist between sessions. Close the running application before copying the database to a secure backup location. Do not share the database publicly: it can contain private customer contact information. Restore backups only with the application stopped. Never overwrite a real database with a demo database.

The application runs on localhost by default. Do not expose it to the public internet without a security and deployment review. It is not a certified accounting, payment, or water-quality compliance system.

## IS 108 research requirement
Your instructor requires secondary data only. Obtain an authorized, documented historical dataset or previously recorded business records (preferably anonymized), cite the source, and enter those records where appropriate. Do not claim that the blank database contains real station data or that invented data is secondary data. No authentic dataset was provided with this package. The application currently supports manual record entry and CSV report export, not bulk CSV import. Historical stock and payment balances must be reconciled separately; current paid-sales reports group payments by order date, not by actual collection date.

## Verification
Run `python -m unittest -v test_db test_portal` for isolated database tests. The tests use temporary files and never insert test data in the real database. Python syntax and all 11 database tests have been checked, including migration, authentication, account linking, order isolation, stock updates, and status tracking. The Streamlit UI still needs to be run and tested on your own machine before business use.

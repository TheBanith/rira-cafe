#!/bin/bash
su - postgres -c "psql -c \"CREATE USER cafeadmin WITH PASSWORD 'cafe2024secure';\""
su - postgres -c "psql -c \"CREATE DATABASE cafe_order_router OWNER cafeadmin;\""
su - postgres -c "psql -c \"GRANT ALL PRIVILEGES ON DATABASE cafe_order_router TO cafeadmin;\""

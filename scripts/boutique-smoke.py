#!/usr/bin/env python3
"""Exercise a complete demo purchase, preserving a separate browser session."""
import datetime
import http.cookiejar
import os
import re
import urllib.parse
import urllib.request

base = os.environ.get('ONLINE_BOUTIQUE_URL', 'http://127.0.0.1:8088').rstrip('/')
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def request(path, fields=None):
    data = None if fields is None else urllib.parse.urlencode(fields).encode()
    with client.open(base + path, data=data, timeout=30) as response:
        assert response.status == 200, response.status
        return response.read().decode()

home = request('/')
match = re.search(r'/product/([A-Za-z0-9]+)', home)
assert match, 'No product links on homepage'
product = match.group(1)
print('PASS home and catalog')
assert 'product_id' in request('/product/' + product)
print('PASS product details')
request('/cart', {'product_id': product, 'quantity': '1'})
cart = request('/cart')
assert '/cart/checkout' in cart and product in cart, 'Item missing from cart'
print('PASS cart storage')
order = request('/cart/checkout', {
    'email': 'local-smoke@example.com', 'street_address': '123 Demo Street',
    'zip_code': '94043', 'city': 'Mountain View', 'state': 'CA', 'country': 'United States',
    'credit_card_number': '4432801561520454', 'credit_card_expiration_month': '12',
    'credit_card_expiration_year': str(datetime.date.today().year + 2), 'credit_card_cvv': '672',
})
assert 'Your order is complete!' in order, 'No checkout confirmation'
print('PASS checkout, payment, shipping and email: order confirmed')

-- Fix Persian names based on live menu at riracafe.menusaz.com

-- Coffee & Hot Drinks
UPDATE menu_items SET name_fa = 'دالگونا' WHERE name = 'Dalgona';
UPDATE menu_items SET name_fa = 'هانی لانگ بلک' WHERE name = 'Honey Long Black';
UPDATE menu_items SET name_fa = 'وایت چاکلت' WHERE name = 'White Chocolate';
UPDATE menu_items SET name_fa = 'اسپرسو' WHERE name = 'Espresso';
UPDATE menu_items SET name_fa = 'اسپرسو رومانو' WHERE name = 'Espresso Romano';
UPDATE menu_items SET name_fa = 'اسپرسو سینامون' WHERE name = 'Cinnamon Espresso';
UPDATE menu_items SET name_fa = 'امریکانو' WHERE name = 'Americano';
UPDATE menu_items SET name_fa = 'کن پانا' WHERE name = 'Con Panna';
UPDATE menu_items SET name_fa = 'اسپرسو تونیک' WHERE name = 'Espresso Tonic';
UPDATE menu_items SET name_fa = 'افوگاتو' WHERE name = 'Affogato';
UPDATE menu_items SET name_fa = 'لاته' WHERE name = 'Latte';
UPDATE menu_items SET name_fa = 'موکا' WHERE name = 'Mocha';
UPDATE menu_items SET name_fa = 'کاپوچینو' WHERE name = 'Cappuccino';
UPDATE menu_items SET name_fa = 'هات لوتوس' WHERE name = 'Hot Lotus';
UPDATE menu_items SET name_fa = 'هات چاکلت' WHERE name = 'Hot Chocolate';
UPDATE menu_items SET name_fa = 'چاکلت پاپس' WHERE name = 'Chocolate Pops';
UPDATE menu_items SET name_fa = 'کارامل ماکیاتو' WHERE name = 'Caramel Macchiato';

-- Persian Sharbat
UPDATE menu_items SET name_fa = 'زعفران' WHERE name = 'Saffron Sharbat';
UPDATE menu_items SET name_fa = 'نعنا فلفلی' WHERE name = 'Peppermint Sharbat';

-- Milkshakes
UPDATE menu_items SET name_fa = 'شیک شکلات' WHERE name = 'Chocolate Shake';
UPDATE menu_items SET name_fa = 'شیک لوتوس' WHERE name = 'Lotus Shake';
UPDATE menu_items SET name_fa = 'شیک وانیلا' WHERE name = 'Vanilla Shake';
UPDATE menu_items SET name_fa = 'منگو شیک' WHERE name = 'Mango Shake';
UPDATE menu_items SET name_fa = 'پاور شیک' WHERE name = 'Power Shake';
UPDATE menu_items SET name_fa = 'پینک شیک' WHERE name = 'Pink Shake';

-- Tea & Herbal Tea
UPDATE menu_items SET name_fa = 'دمنوش هارو ( بهار )' WHERE name = 'Spring Tea';
UPDATE menu_items SET name_fa = 'دمنوش کا ( تابستان )' WHERE name = 'Summer Tea';
UPDATE menu_items SET name_fa = 'دمنوش آکی ( پاییز )' WHERE name = 'Autumn Tea';
UPDATE menu_items SET name_fa = 'دمنوش فویو ( زمستان )' WHERE name = 'Winter Tea';
UPDATE menu_items SET name_fa = 'چای دمی' WHERE name = 'Brewed Tea';
UPDATE menu_items SET name_fa = 'چای ماسالا' WHERE name = 'Masala Tea';

-- Mocktails
UPDATE menu_items SET name_fa = 'كوكونات موهيتو' WHERE name = 'Coconut Mojito';
UPDATE menu_items SET name_fa = 'لیموناد' WHERE name = 'Lemonade';
UPDATE menu_items SET name_fa = 'موهیتو' WHERE name = 'Mojito';
UPDATE menu_items SET name_fa = 'پینا کولادا' WHERE name = 'Pina Colada';

-- Soft Drinks
UPDATE menu_items SET name_fa = 'کوکاکولا' WHERE name = 'Coca-Cola';
UPDATE menu_items SET name_fa = 'اسپرایت' WHERE name = 'Sprite';
UPDATE menu_items SET name_fa = 'فانتا' WHERE name = 'Fanta';
UPDATE menu_items SET name_fa = 'آب' WHERE name = 'Water';

-- Desserts
UPDATE menu_items SET name_fa = 'کیک برزیلی' WHERE name = 'Brazilian Cake';
UPDATE menu_items SET name_fa = 'کیک شکاتی' WHERE name = 'Moist Chocolate Cake';

-- Salads
UPDATE menu_items SET name_fa = 'سالاد سزار مرغ سوخاری' WHERE name = 'Fried Chicken Caesar';
UPDATE menu_items SET name_fa = 'سالاد سزار مرغ گریل' WHERE name = 'Grilled Chicken Caesar';

-- Fried Items
UPDATE menu_items SET name_fa = 'فیله سوخاری' WHERE name = 'Fried Fillet';
UPDATE menu_items SET name_fa = 'مینی استریپس' WHERE name = 'Mini Strips';
UPDATE menu_items SET name_fa = 'قارچ سوخاری' WHERE name = 'Fried Mushroom';
UPDATE menu_items SET name_fa = 'استروگانف مرغ' WHERE name = 'Chicken Stroganoff';
UPDATE menu_items SET name_fa = 'استروگانف گوشت' WHERE name = 'Beef Stroganoff';
UPDATE menu_items SET name_fa = 'استیک مرغ' WHERE name = 'Chicken Steak';

-- Appetizers
UPDATE menu_items SET name_fa = 'سیب‌زمینی آلفردو' WHERE name = 'Alfredo Cheese Fries';
UPDATE menu_items SET name_fa = 'سیب‌زمینی بیکن' WHERE name = 'Bacon Cheese Fries';
UPDATE menu_items SET name_fa = 'سیب‌زمینی سرخ‌شده' WHERE name = 'French Fries';

-- Sandwiches
UPDATE menu_items SET name_fa = 'ساندویچ پولد بیف' WHERE name = 'Pulled Beef Sandwich';
UPDATE menu_items SET name_fa = 'ساندویچ پستو مرغ' WHERE name = 'Chicken Pesto Sandwich';

-- Pasta
UPDATE menu_items SET name_fa = 'فتوچینی آلفردو گوشت' WHERE name = 'Fettuccine Beef Alfredo';
UPDATE menu_items SET name_fa = 'فتوچینی مرغ مارینارا' WHERE name = 'Fettuccine Chicken Marinara';
UPDATE menu_items SET name_fa = 'فتوچینی مرغ پستو' WHERE name = 'Fettuccine Chicken Pesto';
UPDATE menu_items SET name_fa = 'پنه آلفردو' WHERE name = 'Penne Alfredo';

-- Burgers
UPDATE menu_items SET name_fa = 'برگر کاراملی' WHERE name = 'Caramelized Burger';
UPDATE menu_items SET name_fa = 'برگر کلاسیک' WHERE name = 'Classic Burger';
UPDATE menu_items SET name_fa = 'برگر بیکن' WHERE name = 'Bacon Burger';
UPDATE menu_items SET name_fa = 'برگر زینگر' WHERE name = 'Zinger Burger';
UPDATE menu_items SET name_fa = 'برگر قارچی' WHERE name = 'Mushroom Burger';
UPDATE menu_items SET name_fa = 'برگر تند' WHERE name = 'Hot Burger';
UPDATE menu_items SET name_fa = 'چیزبرگر' WHERE name = 'Cheeseburger';

-- Pizza
UPDATE menu_items SET name_fa = 'پیتزا استیک' WHERE name = 'Steak Pizza';
UPDATE menu_items SET name_fa = 'پیتزا بیکن' WHERE name = 'Bacon Pizza';
UPDATE menu_items SET name_fa = 'پیتزا سیر و استیک' WHERE name = 'Garlic & Steak Pizza';
UPDATE menu_items SET name_fa = 'پیتزا مارگاریتا' WHERE name = 'Margherita Pizza';
UPDATE menu_items SET name_fa = 'پیتزا میت‌بال' WHERE name = 'Meatball Pizza';
UPDATE menu_items SET name_fa = 'نان سیر' WHERE name = 'Garlic Bread';
UPDATE menu_items SET name_fa = 'پیتزا پولد بیف' WHERE name = 'Pulled Beef Pizza';
UPDATE menu_items SET name_fa = 'پیتزا پپرونی' WHERE name = 'Pepperoni Pizza';
UPDATE menu_items SET name_fa = 'پیتزا مرغ' WHERE name = 'Chicken Pizza';
UPDATE menu_items SET name_fa = 'پیتزا مرغ پستو' WHERE name = 'Chicken Pesto Pizza';

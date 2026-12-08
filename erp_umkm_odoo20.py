import sqlite3
from datetime import datetime

class Odoo20UMKMDatabase:
    def __init__(self, db_name="erp_umkm_odoo20.db"):
        self.conn = sqlite3.connect(db_name)
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.cursor = self.conn.cursor()
        self.create_tables()

    def create_tables(self):
        # 1. Master Data: res.partner (Customer & Vendor)
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS res_partner (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            partner_type TEXT CHECK(partner_type IN ('customer', 'vendor')) NOT NULL,
            email TEXT,
            phone TEXT
        );
        """)

        # 2. Master Data: product.product
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS product_product (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            cost_price REAL NOT NULL,
            sales_price REAL NOT NULL,
            qty_available INTEGER DEFAULT 0,
            website_published BOOLEAN DEFAULT 1
        );
        """)

        # 3. Modul Sales: sale.order & sale.order.line
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS sale_order (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            partner_id INTEGER NOT NULL,
            source TEXT DEFAULT 'Sales',
            state TEXT CHECK(state IN ('draft', 'sale', 'cancel')) DEFAULT 'draft',
            amount_total REAL DEFAULT 0,
            date_order TEXT,
            FOREIGN KEY (partner_id) REFERENCES res_partner(id)
        );
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS sale_order_line (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            product_uom_qty INTEGER NOT NULL,
            price_unit REAL NOT NULL,
            price_subtotal REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES sale_order(id),
            FOREIGN KEY (product_id) REFERENCES product_product(id)
        );
        """)

        # 4. Modul Purchase: purchase.order & purchase.order.line
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS purchase_order (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            partner_id INTEGER NOT NULL,
            state TEXT CHECK(state IN ('draft', 'purchase', 'cancel')) DEFAULT 'draft',
            amount_total REAL DEFAULT 0,
            date_order TEXT,
            FOREIGN KEY (partner_id) REFERENCES res_partner(id)
        );
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS purchase_order_line (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            product_qty INTEGER NOT NULL,
            price_unit REAL NOT NULL,
            price_subtotal REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES purchase_order(id),
            FOREIGN KEY (product_id) REFERENCES product_product(id)
        );
        """)

        # 5. Modul Inventory: stock.picking & stock.move
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS stock_picking (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            picking_type TEXT CHECK(picking_type IN ('incoming', 'outgoing')) NOT NULL,
            origin TEXT NOT NULL,
            state TEXT DEFAULT 'done',
            date_done TEXT
        );
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS stock_move (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            picking_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            qty_done INTEGER NOT NULL,
            move_type TEXT CHECK(move_type IN ('in', 'out')) NOT NULL,
            FOREIGN KEY (picking_id) REFERENCES stock_picking(id),
            FOREIGN KEY (product_id) REFERENCES product_product(id)
        );
        """)

        # 6. Modul Akuntansi: account.move
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS account_move (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            move_type TEXT CHECK(move_type IN ('out_invoice', 'in_bill')) NOT NULL,
            partner_id INTEGER NOT NULL,
            ref_origin TEXT NOT NULL,
            amount_total REAL NOT NULL,
            state TEXT CHECK(state IN ('draft', 'posted', 'paid')) DEFAULT 'draft',
            date_invoice TEXT,
            FOREIGN KEY (partner_id) REFERENCES res_partner(id)
        );
        """)
        self.conn.commit()

    def add_partner(self, name, partner_type, email="", phone=""):
        self.cursor.execute(
            "INSERT INTO res_partner (name, partner_type, email, phone) VALUES (?, ?, ?, ?)",
            (name, partner_type, email, phone)
        )
        self.conn.commit()
        return self.cursor.lastrowid

    def add_product(self, name, cost_price, sales_price, qty_available=0, website_published=True):
        self.cursor.execute(
            "INSERT INTO product_product (name, cost_price, sales_price, qty_available, website_published) VALUES (?, ?, ?, ?, ?)",
            (name, cost_price, sales_price, qty_available, int(website_published))
        )
        self.conn.commit()
        return self.cursor.lastrowid

    def get_website_catalog(self):
        self.cursor.execute("SELECT id, name, sales_price, qty_available FROM product_product WHERE website_published = 1")
        return self.cursor.fetchall()

    def create_and_confirm_purchase(self, po_number, vendor_id, product_id, qty, cost_unit):
        subtotal = qty * cost_unit
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        self.cursor.execute(
            "INSERT INTO purchase_order (name, partner_id, state, amount_total, date_order) VALUES (?, ?, 'purchase', ?, ?)",
            (po_number, vendor_id, subtotal, now)
        )
        po_id = self.cursor.lastrowid

        self.cursor.execute(
            "INSERT INTO purchase_order_line (order_id, product_id, product_qty, price_unit, price_subtotal) VALUES (?, ?, ?, ?, ?)",
            (po_id, product_id, qty, cost_unit, subtotal)
        )

        picking_name = f"WH/IN/{po_number}"
        self.cursor.execute(
            "INSERT INTO stock_picking (name, picking_type, origin, state, date_done) VALUES (?, 'incoming', ?, 'done', ?)",
            (picking_name, po_number, now)
        )
        picking_id = self.cursor.lastrowid
        self.cursor.execute(
            "INSERT INTO stock_move (picking_id, product_id, qty_done, move_type) VALUES (?, ?, ?, 'in')",
            (picking_id, product_id, qty)
        )
        self.cursor.execute("UPDATE product_product SET qty_available = qty_available + ? WHERE id = ?", (qty, product_id))

        bill_name = f"BILL/{po_number}"
        self.cursor.execute(
            "INSERT INTO account_move (name, move_type, partner_id, ref_origin, amount_total, state, date_invoice) VALUES (?, 'in_bill', ?, ?, ?, 'posted', ?)",
            (bill_name, vendor_id, po_number, subtotal, now)
        )
        self.conn.commit()
        print(f"[PURCHASE SUKSES] {po_number} | Stok +{qty} | Tagihan Vendor {bill_name} (Posted): Rp{subtotal:,.0f}")

    def create_and_confirm_sale(self, so_number, customer_id, product_id, qty, source="Website"):
        self.cursor.execute("SELECT name, sales_price, qty_available FROM product_product WHERE id = ?", (product_id,))
        prod = self.cursor.fetchone()
        if not prod:
            print("[ERROR] Produk tidak ditemukan!")
            return

        prod_name, sales_price, current_stock = prod

        if qty > current_stock:
            print(f"[DIBLOKIR - ANTI STOK MINUS] Gagal memproses {so_number} ({prod_name}). Permintaan: {qty}, Stok tersedia: {current_stock}.")
            return

        subtotal = qty * sales_price
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        self.cursor.execute(
            "INSERT INTO sale_order (name, partner_id, source, state, amount_total, date_order) VALUES (?, ?, ?, 'sale', ?, ?)",
            (so_number, customer_id, source, subtotal, now)
        )
        so_id = self.cursor.lastrowid

        self.cursor.execute(
            "INSERT INTO sale_order_line (order_id, product_id, product_uom_qty, price_unit, price_subtotal) VALUES (?, ?, ?, ?, ?)",
            (so_id, product_id, qty, sales_price, subtotal)
        )

        picking_name = f"WH/OUT/{so_number}"
        self.cursor.execute(
            "INSERT INTO stock_picking (name, picking_type, origin, state, date_done) VALUES (?, 'outgoing', ?, 'done', ?)",
            (picking_name, so_number, now)
        )
        picking_id = self.cursor.lastrowid
        self.cursor.execute(
            "INSERT INTO stock_move (picking_id, product_id, qty_done, move_type) VALUES (?, ?, ?, 'out')",
            (picking_id, product_id, qty)
        )
        self.cursor.execute("UPDATE product_product SET qty_available = qty_available - ? WHERE id = ?", (qty, product_id))

        inv_name = f"INV/{so_number}"
        self.cursor.execute(
            "INSERT INTO account_move (name, move_type, partner_id, ref_origin, amount_total, state, date_invoice) VALUES (?, 'out_invoice', ?, ?, ?, 'posted', ?)",
            (inv_name, customer_id, so_number, subtotal, now)
        )
        self.conn.commit()
        print(f"[SALES/{source.upper()} SUKSES] {so_number} | Stok -{qty} | Faktur {inv_name} (Posted): Rp{subtotal:,.0f}")

    def pay_account_move(self, move_name):
        self.cursor.execute("UPDATE account_move SET state = 'paid' WHERE name = ?", (move_name,))
        self.conn.commit()
        print(f"[AKUNTANSI] Dokumen {move_name} berstatus PAID.")

    def print_financial_and_stock_summary(self):
        print("\n=== LAPORAN STOK PRODUK (INVENTORY) ===")
        for row in self.cursor.execute("SELECT id, name, qty_available, sales_price, website_published FROM product_product"):
            status_web = "Published" if row[4] else "Unpublished"
            print(f"ID:{row[0]} | {row[1]} | Stok: {row[2]} unit | Harga Jual: Rp{row[3]:,.0f} | Web: {status_web}")

        print("\n=== REKAPITULASI LABA RUGI SEDERHANA (AKUNTANSI) ===")
        self.cursor.execute("SELECT COALESCE(SUM(amount_total), 0) FROM account_move WHERE move_type = 'out_invoice' AND state IN ('posted', 'paid')")
        pendapatan = self.cursor.fetchone()[0]

        self.cursor.execute("SELECT COALESCE(SUM(amount_total), 0) FROM account_move WHERE move_type = 'in_bill' AND state IN ('posted', 'paid')")
        pengeluaran = self.cursor.fetchone()[0]

        laba_rugi = pendapatan - pengeluaran
        print(f"Total Pendapatan (Customer Invoices) : Rp{pendapatan:,.0f}")
        print(f"Total Pengeluaran (Vendor Bills)     : Rp{pengeluaran:,.0f}")
        print(f"Arus Kas / Laba Rugi Bersih          : Rp{laba_rugi:,.0f}\n")

if __name__ == "__main__":
    import os
    if os.path.exists("erp_umkm_odoo20.db"):
        os.remove("erp_umkm_odoo20.db")

    erp = Odoo20UMKMDatabase()

    v1 = erp.add_partner("PT Sumber Bahan Baku", "vendor", "sales@sumberbahan.co.id", "081211112222")
    c1 = erp.add_partner("Budi Santoso (Pelanggan Web)", "customer", "budi@gmail.com", "081399998888")

    p1 = erp.add_product("Kopi Arabika Gayo 250gr", cost_price=45000, sales_price=75000, qty_available=5, website_published=True)
    p2 = erp.add_product("Drip Bag Coffee Box", cost_price=30000, sales_price=55000, qty_available=0, website_published=True)

    print("=== ETALASE WEBSITE UMKM (PUBLISHED) ===")
    for item in erp.get_website_catalog():
        print(f"- {item[1]} | Rp{item[2]:,.0f} (Tersedia: {item[3]} unit)")
    print()

    erp.create_and_confirm_purchase("PO0001", vendor_id=v1, product_id=p2, qty=20, cost_unit=30000)
    erp.create_and_confirm_sale("SO0001", customer_id=c1, product_id=p1, qty=3, source="Website")
    erp.create_and_confirm_sale("SO0002", customer_id=c1, product_id=p2, qty=10, source="Website")
    erp.create_and_confirm_sale("SO0003", customer_id=c1, product_id=p1, qty=10, source="Sales")

    erp.pay_account_move("INV/SO0001")
    erp.pay_account_move("BILL/PO0001")
    erp.print_financial_and_stock_summary()


        

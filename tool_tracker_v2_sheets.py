import streamlit as st
from streamlit_gsheets import GSheetsConnection
import pandas as pd
import hashlib
from datetime import datetime

# --- CONFIG ---
st.set_page_config(page_title="Community Tool Hub", layout="wide", page_icon="🛠️")

# --- CONNECT TO GOOGLE SHEETS ---
# This looks for the URL in your .streamlit/secrets.toml file
conn = st.connection("gsheets", type=GSheetsConnection)

def get_all_data(worksheet_name):
    # ttl=0 ensures we get fresh data every time we refresh
    return conn.read(worksheet=worksheet_name, ttl=0).dropna(how="all")

def update_sheet(df, worksheet_name):
    conn.update(worksheet=worksheet_name, data=df)

def make_hashes(password):
    return hashlib.sha256(str.encode(password)).hexdigest()

# --- INITIALIZE SESSION STATE ---
if 'logged_in' not in st.session_state:
    st.session_state.update({'logged_in': False, 'user': None, 'role': None})

# --- LOGIN / SIGNUP ---
if not st.session_state['logged_in']:
    st.title("🔐 Community Tool Hub Login")
    users_df = get_all_data("Users")
    
    choice = st.sidebar.selectbox("Menu", ["Login", "Register"])
    
    if choice == "Login":
        u = st.text_input("Username")
        p = st.text_input("Password", type='password')
        if st.button("Login"):
            hashed_p = make_hashes(p)
            user_match = users_df[(users_df['username'] == u) & (users_df['password'] == hashed_p)]
            if not user_match.empty:
                st.session_state.update({
                    'logged_in': True, 
                    'user': u, 
                    'role': user_match.iloc[0]['role']
                })
                st.rerun()
            else:
                st.error("Incorrect username or password.")
                
    else: # Register
        new_u = st.text_input("Choose Username")
        new_p = st.text_input("Choose Password", type='password')
        if st.button("Create Account"):
            if new_u in users_df['username'].values:
                st.error("Username already taken!")
            else:
                new_user_row = pd.DataFrame([{"username": new_u, "password": make_hashes(new_p), "role": "User"}])
                updated_users = pd.concat([users_df, new_user_row], ignore_index=True)
                update_sheet(updated_users, "Users")
                st.success("Account created! You can now login.")
    st.stop()

# --- MAIN APP INTERFACE ---
current_user = st.session_state['user']
is_admin = st.session_state['role'] == 'Admin'

st.sidebar.title(f"Welcome, {current_user}!")
if st.sidebar.button("Log Out"):
    st.session_state.update({'logged_in': False, 'user': None, 'role': None})
    st.rerun()

# --- LOAD APP DATA ---
items_df = get_all_data("Items")
msgs_df = get_all_data("Messages")
notifs_df = get_all_data("Notifications")

# --- TABS ---
tab_list = ["📦 Inventory", "👤 Neighbors", "⚙️ My Tools", "💬 Messages"]
if is_admin:
    tab_list.append("🛡️ Admin")
tabs = st.tabs(tab_list)

# 1. INVENTORY TAB
with tabs[0]:
    st.subheader("Community Inventory")
    st.dataframe(items_df, use_container_width=True, hide_index=True)
    
    col1, col2 = st.columns(2)
    with col1:
        st.info("Borrow an Item")
        available = items_df[items_df['status'] == 'Available']
        item_choice = st.selectbox("Select Item", ["None"] + list(available['name']))
        if st.button("Check Out") and item_choice != "None":
            # Update Item Status
            idx = items_df[items_df['name'] == item_choice].index[0]
            owner = items_df.at[idx, 'owner']
            items_df.at[idx, 'status'] = 'Checked Out'
            items_df.at[idx, 'current_holder'] = current_user
            update_sheet(items_df, "Items")
            
            # Send Notification to Owner
            new_note = pd.DataFrame([{"recipient": owner, "message": f"{current_user} borrowed your {item_choice}", "is_read": 0}])
            updated_notes = pd.concat([notifs_df, new_note], ignore_index=True)
            update_sheet(updated_notes, "Notifications")
            st.rerun()

# 2. NEIGHBORS TAB
with tabs[1]:
    st.subheader("Browse by Neighbor")
    all_users = get_all_data("Users")['username'].unique()
    target = st.selectbox("Whose tools do you want to see?", all_users)
    neighbor_tools = items_df[items_df['owner'] == target]
    st.table(neighbor_tools[['name', 'status', 'current_holder']])

# 3. MY TOOLS TAB
with tabs[2]:
    c1, c2 = st.columns(2)
    with c1:
        st.write("### Register a New Tool")
        t_name = st.text_input("Tool Name")
        if st.button("Add to System"):
            new_tool = pd.DataFrame([{"name": t_name, "owner": current_user, "status": "Available", "current_holder": "None"}])
            updated_items = pd.concat([items_df, new_tool], ignore_index=True)
            update_sheet(updated_items, "Items")
            st.success(f"Added {t_name}!")
            st.rerun()
    with c2:
        st.write("### Remove My Tools")
        my_stuff = items_df[items_df['owner'] == current_user]
        to_del = st.selectbox("Delete which item?", ["None"] + list(my_stuff['name']))
        if st.button("Confirm Delete") and to_del != "None":
            updated_items = items_df[items_df['name'] != to_del]
            update_sheet(updated_items, "Items")
            st.rerun()

# 4. MESSAGES TAB
with tabs[3]:
    m1, m2 = st.columns([1,2])
    with m1:
        st.write("### Send Note")
        send_to = st.selectbox("Recipient", all_users)
        body = st.text_area("Message Content")
        if st.button("Send"):
            new_m = pd.DataFrame([{
                "sender": current_user, "recipient": send_to, 
                "content": body, "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"), "is_read": 0
            }])
            updated_msgs = pd.concat([msgs_df, new_m], ignore_index=True)
            update_sheet(updated_msgs, "Messages")
            st.success("Sent!")
    with m2:
        st.write("### Inbox")
        my_inbox = msgs_df[msgs_df['recipient'] == current_user].iloc[::-1] # Show newest first
        if not my_inbox.empty:
            for _, row in my_inbox.iterrows():
                with st.expander(f"From: {row['sender']} | {row['timestamp']}"):
                    st.write(row['content'])
        else:
            st.write("No messages yet.")

# 5. ADMIN TAB
if is_admin:
    with tabs[4]:
        st.subheader("🛡️ Master Inventory Control")
        st.write("As an Admin, you can remove any item from the system.")
        all_it = items_df['name'].unique()
        kill_it = st.selectbox("Force Delete Item", ["None"] + list(all_it))
        if st.button("Admin Delete") and kill_it != "None":
            updated_items = items_df[items_df['name'] != kill_it]
            update_sheet(updated_items, "Items")
            st.rerun()
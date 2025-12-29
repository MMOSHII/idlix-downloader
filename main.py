from utils.idlixHelper import IdlixHelper, logger
import streamlit as st
import inquirer
import threading
import time
import os

RETRY_LIMIT: int = 3

def retry(func, *args, **kwargs):
    for _ in range(RETRY_LIMIT):
        result = func(*args, **kwargs)
        if result and result.get("status"):
            return result
        time.sleep(1)
    return {"status": False, "message": "Maximum retry reached"}



st.set_page_config(
    page_title="Idlix Downloader",
    layout="centered"
)

st.markdown("""
<style>
    .stButton button {
        width: 100%;
        border-radius: 6px;
        font-weight: 500;
    }
    div[data-testid="stStatusWidget"] {
        border-radius: 8px;
    }
    .reportview-container .main .block-container {
        padding-top: 2rem;
    }
</style>
""", unsafe_allow_html=True)


def main():
    st.title("Idlix Downloader")
    st.markdown("Extract and download content streams.")
    st.divider()

    if "idlix_helper" not in st.session_state:
        st.session_state["idlix_helper"] = IdlixHelper() 
    
    if "m3u8_data" not in st.session_state:
        st.session_state["m3u8_data"] = None

    if "video_meta" not in st.session_state:
        st.session_state["video_meta"] = None
        
    if "download_path" not in st.session_state:
        st.session_state["download_path"] = None

    col1, col2 = st.columns([4, 1])
    with col1:
        url = st.text_input(
            "Movie URL", 
            placeholder="https://idlix...", 
            label_visibility="collapsed"
        )
    with col2:
        analyze_btn = st.button("Analyze", type="primary")

    if analyze_btn:
        if not url:
            st.warning("Please enter a valid URL.")
            return

        helper = st.session_state["idlix_helper"]
        
        st.session_state["m3u8_data"] = None
        st.session_state["video_meta"] = None
        st.session_state["download_path"] = None
        
        with st.status("Fetching metadata...", expanded=True) as status:
            st.write("Retrieving video ID...")
            video_data = retry(helper.get_video_data, url)
            
            if not video_data.get("status"):
                status.update(label="Error fetching video data", state="error")
                st.error("Could not retrieve video metadata.")
                return

            st.session_state["video_meta"] = video_data
            st.write(f"Found: **{video_data['video_name']}**")

            st.write("Extracting embed source...")
            embed = retry(helper.get_embed_url)
            if not embed.get("status"):
                status.update(label="Error fetching embed URL", state="error")
                st.error("Could not retrieve embed source.")
                return
            
            st.write("Parsing playlist...")
            m3u8 = retry(helper.get_m3u8_url)
            if not m3u8.get("status"):
                status.update(label="Error fetching M3U8", state="error")
                st.error("Could not retrieve M3U8 playlist.")
                return
            
            st.session_state["m3u8_data"] = m3u8
            status.update(label="Analysis Complete", state="complete")

    if st.session_state["m3u8_data"] and st.session_state["video_meta"]:
        m3u8 = st.session_state["m3u8_data"]
        video_name = st.session_state["video_meta"]["video_name"]
        video_id = st.session_state["video_meta"]["video_id"]

        st.markdown("### Download Manager")
        
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            with c1:
                st.subheader(video_name)
                st.caption(f"ID: {video_id}")
            with c2:
                 st.markdown("![HLS](https://img.shields.io/badge/Format-HLS-grey?style=flat-square)")

            st.markdown("---")

            if m3u8.get("is_variant_playlist"):
                variant_options = {
                    f"{v['resolution']} ({v.get('bandwidth', 0)//1000} kbps)": v 
                    for v in m3u8["variant_playlist"]
                }
                
                sel_col1, sel_col2 = st.columns([2, 1])
                with sel_col1:
                    choice_label = st.selectbox(
                        "Quality", 
                        options=list(variant_options.keys())
                    )
                with sel_col2:
                    st.write("")
                    st.write("")
                    st.markdown(f"**Target:** `{choice_label.split(' ')[0]}`")

                selected_variant = variant_options[choice_label]
                st.session_state["idlix_helper"].set_m3u8_url(selected_variant["uri"])
            else:
                st.info("Single stream detected.")

            st.markdown("---")

            if st.button("Process Video", type="primary"):
                helper = st.session_state["idlix_helper"]
                
                with st.status("Processing...", expanded=True) as status:
                    st.write("Fetching subtitles...")
                    helper.get_subtitle() 
                    
                    st.write("Downloading stream...")
                    result = helper.download_m3u8() 
                    
                    if result.get("status"):
                        saved_path = result.get("path")
                        
                        if os.path.exists(saved_path):
                            st.session_state["download_path"] = saved_path
                            status.update(label="Processing Complete", state="complete")
                        else:
                            status.update(label="File missing", state="error")
                            st.error(f"File not found at: {saved_path}")
                    else:
                        status.update(label="Error processing", state="error")
                        st.error(result.get("message", "Unknown error"))

            if st.session_state["download_path"]:
                file_path = st.session_state["download_path"]
                
                try:
                    file_name = os.path.basename(file_path)
                    file_size = os.path.getsize(file_path) / (1024 * 1024)
                    
                    st.success(f"Ready: {file_name} ({file_size:.2f} MB)")

                    with open(file_path, "rb") as file:
                        st.download_button(
                            label="Save to Device",
                            data=file,
                            file_name=file_name,
                            mime="video/mp4",
                            type="primary"
                        )
                except Exception as e:
                    st.error(f"Error preparing download: {e}")

if __name__ == "__main__":
    main()
import streamlit as st
import streamlit.components.v1 as components
import requests
import pandas as pd
import json
import firebase_admin
from firebase_admin import credentials, firestore

# ---------------------------------------------------------
# 1. 페이지 기본 설정 및 Firebase 초기화
# ---------------------------------------------------------
st.set_page_config(page_title="우리 동네 착한가격업소", page_icon="🍲", layout="wide")


@st.cache_resource
def init_firebase():
    if not firebase_admin._apps:
        # 1. secrets.toml 또는 Streamlit Cloud Secrets에 [firebase] 설정이 있는 경우
        if "firebase" in st.secrets:
            cred_dict = dict(st.secrets["firebase"])
            cred = credentials.Certificate(cred_dict)
        # 2. 로컬 폴더에 firebase_key.json 파일이 있는 경우
        else:
            cred = credentials.Certificate("firebase_key.json")
            
        firebase_admin.initialize_app(cred)
    return firestore.client()


try:
    db = init_firebase()
    firebase_connected = True
except Exception as e:
    firebase_connected = False
    st.sidebar.warning(f"Firebase 연결 대기 중: {e}")


# ---------------------------------------------------------
# 2. 공공데이터 API 호출 및 카카오 Geocoding 함수
# ---------------------------------------------------------
@st.cache_data(ttl=3600)
def fetch_good_price_stores(region_keyword: str):
    """공공데이터포털에서 착한가격업소 데이터를 조회하고 지역명으로 필터링합니다."""
    endpoint = st.secrets.get("DATA_GO_KR_ENDPOINT", "")
    api_key = st.secrets.get("DATA_GO_KR_API_KEY", "")

    # 공공데이터 API 호출 시도
    if endpoint and api_key and "여기에" not in api_key:
        try:
            params = {
                "serviceKey": api_key,
                "page": 1,
                "perPage": 100,
                "returnType": "JSON",
            }
            res = requests.get(endpoint, params=params, timeout=5)
            if res.status_code == 200:
                data = res.json().get("data", [])
                if data:
                    df = pd.DataFrame(data)
                    # 실제 API 컬럼명에 맞게 매핑 (행정안전부 표준 컬럼 기준)
                    # 예: 업소명, 주소, 업종, 메뉴1, 가격1
                    filtered = df[df["주소"].str.contains(region_keyword, na=False)]
                    if not filtered.empty:
                        return filtered.to_dict(orient="records")
        except Exception as e:
            st.toast(f"API 호출 오류로 샘플 데이터를 표시합니다: {e}")

    # API 키 설정 전이나 테스트를 위한 샘플 데이터 (서울 지역 기준)
    sample_data = [
        {
            "업소명": "명동할머니국수",
            "업종": "한식",
            "주소": "서울특별시 중구 명동1길 38",
            "메뉴1": "두부국수",
            "가격1": "6,000원",
            "연락처": "02-778-2705",
        },
        {
            "업소명": "을지로착한백반",
            "업종": "한식",
            "주소": "서울특별시 중구 을지로 157",
            "메뉴1": "김치찌개백반",
            "가격1": "7,000원",
            "연락처": "02-2266-1234",
        },
        {
            "업소명": "종로가성비칼국수",
            "업종": "한식",
            "주소": "서울특별시 종로구 종로 99",
            "메뉴1": "손칼국수",
            "가격1": "6,500원",
            "연락처": "02-732-5678",
        },
        {
            "업소명": "마포알뜰미용실",
            "업종": "이미용업",
            "주소": "서울특별시 마포구 독막로 67",
            "메뉴1": "커트",
            "가격1": "10,000원",
            "연락처": "02-334-9876",
        },
        {
            "업소명": "강남행복분식",
            "업종": "한식",
            "주소": "서울특별시 강남구 테헤란로 152",
            "메뉴1": "떡볶이+순대세트",
            "가격1": "6,000원",
            "연락처": "02-555-4321",
        },
    ]
    return [s for s in sample_data if region_keyword in s["주소"]] or sample_data


@st.cache_data(ttl=86400)
def get_coordinates(address: str):
    """카카오 로컬 REST API를 이용해 도로명 주소를 위도(lat), 경도(lng)로 변환합니다."""
    rest_key = st.secrets.get("KAKAO_REST_API_KEY", "")
    if not rest_key or "여기에" in rest_key:
        # 키 미입력 시 기본 좌표(서울시청 부근) 반환
        return 37.5665, 126.9780

    url = "https://dapi.kakao.com/v2/local/search/address.json"
    headers = {"Authorization": f"KakaoAK {rest_key}"}
    try:
        res = requests.get(url, headers=headers, params={"query": address}, timeout=3)
        if res.status_code == 200:
            docs = res.json().get("documents", [])
            if docs:
                return float(docs[0]["y"]), float(docs[0]["x"])
    except Exception:
        pass
    return 37.5665, 126.9780


# ---------------------------------------------------------
# 3. 카카오 지도 HTML 렌더링 함수
# ---------------------------------------------------------
def render_kakao_map(stores_with_coords):
    js_key = st.secrets.get("KAKAO_JS_API_KEY", "")
    if not js_key or "여기에" in js_key:
        st.info(
            "💡 `.streamlit/secrets.toml`에 `KAKAO_JS_API_KEY`를 입력하면 이곳에 카카오 지도가 표시됩니다."
        )
        return

    center_lat = stores_with_coords[0]["lat"] if stores_with_coords else 37.5665
    center_lng = stores_with_coords[0]["lng"] if stores_with_coords else 126.9780
    markers_json = json.dumps(stores_with_coords, ensure_ascii=False)

    map_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            html, body {{ width: 100%; height: 100%; margin: 0; padding: 0; }}
            #map {{ width: 100%; height: 480px; border-radius: 10px; background-color: #f0f2f6; }}
            .info-box {{ padding: 8px 12px; font-size: 13px; line-height: 1.5; min-width: 180px; }}
            .info-title {{ font-weight: bold; color: #1E88E5; font-size: 14px; }}
        </style>
    </head>
    <body>
        <div id="map"></div>
        <script>
            function initKakaoMap() {{
                kakao.maps.load(function() {{
                    var container = document.getElementById('map');
                    var options = {{
                        center: new kakao.maps.LatLng({center_lat}, {center_lng}),
                        level: 5
                    }};
                    var map = new kakao.maps.Map(container, options);
                    var stores = {markers_json};
                    var bounds = new kakao.maps.LatLngBounds();

                    stores.forEach(function(store) {{
                        var pos = new kakao.maps.LatLng(store.lat, store.lng);
                        var marker = new kakao.maps.Marker({{ map: map, position: pos }});
                        bounds.extend(pos);

                        var iwContent = `
                            <div class="info-box">
                                <div class="info-title">${{store.업소명}}</div>
                                <div>업종: ${{store.업종}}</div>
                                <div>대표메뉴: <b>${{store.메뉴1}} (${{store.가격1}})</b></div>
                                <div style="color:#666; font-size:11px;">${{store.주소}}</div>
                            </div>
                        `;
                        var infowindow = new kakao.maps.InfoWindow({{ content: iwContent, removable: true }});
                        kakao.maps.event.addListener(marker, 'click', function() {{
                            infowindow.open(map, marker);
                        }});
                    }});

                    if (stores.length > 1) {{
                        map.setBounds(bounds);
                    }}
                }});
            }}

            // 동적으로 SDK 스크립트 로드 및 에러 확인
            var script = document.createElement('script');
            script.src = "https://dapi.kakao.com/v2/maps/sdk.js?appkey={js_key}&autoload=false";
            script.onload = initKakaoMap;
            script.onerror = function() {{
                document.getElementById('map').innerHTML = 
                    "<div style='padding:20px; color:red;'>❌ 카카오맵 SDK 로드 실패: JS 키, 도메인(localhost:8501) 등록, 또는 카카오맵 API 활성화(ON) 상태를 확인해주세요.</div>";
            }};
            document.head.appendChild(script);
        </script>
    </body>
    </html>
    """
    components.html(map_html, height=500)


# ---------------------------------------------------------
# 4. Firebase Firestore 북마크 CRUD 함수
# ---------------------------------------------------------
def add_bookmark(user_id: str, store: dict, memo: str):
    if not firebase_connected:
        st.error("Firebase가 연결되지 않았습니다.")
        return
    doc_id = f"{user_id}_{store['업소명']}"
    db.collection("bookmarks").document(doc_id).set(
        {
            "user_id": user_id,
            "업소명": store.get("업소명", ""),
            "업종": store.get("업종", ""),
            "주소": store.get("주소", ""),
            "메뉴1": store.get("메뉴1", ""),
            "가격1": store.get("가격1", ""),
            "memo": memo,
            "created_at": firestore.SERVER_TIMESTAMP,
        }
    )


def get_bookmarks(user_id: str):
    if not firebase_connected:
        return []
    docs = db.collection("bookmarks").where("user_id", "==", user_id).stream()
    return [{"id": doc.id, **doc.to_dict()} for doc in docs]


def delete_bookmark(doc_id: str):
    if firebase_connected:
        db.collection("bookmarks").document(doc_id).delete()


# ---------------------------------------------------------
# 5. 메인 UI 레이아웃 구성
# ---------------------------------------------------------
st.title("🍲 우리 동네 착한가격업소 지도 & 북마크")
st.caption("행정안전부 착한가격업소 데이터 + 카카오맵 + Firebase 실시간 북마크")

# 사이드바: 사용자 닉네임(북마크 구분용) 및 지역 검색
with st.sidebar:
    st.header("🔍 검색 및 사용자 설정")
    user_id = st.text_input("내 닉네임 (북마크 저장용)", value="guest_user")
    region_input = st.text_input("지역명 검색 (시/구/동)", value="서울")
    category_filter = st.selectbox(
        "업종 필터", ["전체", "한식", "중식", "일식", "양식", "이미용업", "기타"]
    )

# 데이터 조회 및 좌표 변환
raw_stores = fetch_good_price_stores(region_input)
if category_filter != "전체":
    raw_stores = [s for s in raw_stores if category_filter in s.get("업종", "")]

stores_with_coords = []
for s in raw_stores:
    lat, lng = get_coordinates(s.get("주소", ""))
    s_copy = s.copy()
    s_copy["lat"] = lat
    s_copy["lng"] = lng
    stores_with_coords.append(s_copy)

# 2단 레이아웃: 좌측(지도 & 업소 목록), 우측(내 북마크)
col_map, col_bookmark = st.columns([2, 1])

with col_map:
    st.subheader(f"📍 '{region_input}' 착한가격업소 지도 ({len(stores_with_coords)}곳)")
    render_kakao_map(stores_with_coords)

    st.subheader("📋 업소 목록 및 북마크 추가")
    for idx, store in enumerate(stores_with_coords):
        with st.expander(
            f"**{store['업소명']}** | {store.get('메뉴1', '-')} ({store.get('가격1', '-')})"
        ):
            st.write(f"- **업종:** {store.get('업종', '-')}")
            st.write(f"- **주소:** {store.get('주소', '-')}")
            st.write(f"- **연락처:** {store.get('연락처', '정보 없음')}")

            c1, c2 = st.columns([3, 1])
            memo_text = c1.text_input(
                "한줄 메모",
                placeholder="예: 점심시간 웨이팅 있음, 국물 진함",
                key=f"memo_{idx}",
            )
            if c2.button("⭐ 북마크", key=f"btn_{idx}", use_container_width=True):
                add_bookmark(user_id, store, memo_text)
                st.success(f"'{store['업소명']}' 저장 완료!")
                st.rerun()

with col_bookmark:
    st.subheader(f"⭐ {user_id}님의 단골 업소")
    bookmarks = get_bookmarks(user_id)
    if not bookmarks:
        st.info(
            "아직 저장된 착한가격업소가 없습니다. 왼쪽 목록에서 북마크를 추가해보세요!"
        )
    else:
        for bm in bookmarks:
            with st.container(border=True):
                st.markdown(f"**{bm['업소명']}** `{bm.get('업종', '')}`")
                st.caption(f"🍽️ {bm.get('메뉴1', '')} : {bm.get('가격1', '')}")
                st.caption(f"📍 {bm.get('주소', '')}")
                if bm.get("memo"):
                    st.info(f"💬 {bm['memo']}")
                if st.button("삭제", key=f"del_{bm['id']}", type="secondary"):
                    delete_bookmark(bm["id"])
                    st.rerun()

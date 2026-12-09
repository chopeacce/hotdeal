// 구글 로그인(찜 목록 동기화) 설정
// Firebase 콘솔 → 프로젝트 설정 → 내 앱(웹)에 나오는 firebaseConfig 값을 아래에 넣으면 로그인 버튼이 켜져요.
// 이 값들은 공개돼도 괜찮은 값이에요. 실제 보안은 Firestore 규칙(firestore.rules)이 지켜요.
window.FIREBASE_CONFIG = null;
/* 예시
window.FIREBASE_CONFIG = {
  apiKey: "...",
  authDomain: "....firebaseapp.com",
  projectId: "...",
  storageBucket: "....firebasestorage.app",
  messagingSenderId: "...",
  appId: "..."
};
*/

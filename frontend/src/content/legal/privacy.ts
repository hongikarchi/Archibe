/**
 * Privacy policy. Every statement describes what the code does today: change the text
 * in the same PR as the behaviour (retention: backend apps/accounts/deletion.py).
 * OpenAI is not listed because no user data goes there today. Before report text is ever sent
 * to it, add it to sections 4 and 5.
 */
import { operatorText } from './operator.ts'
import type { LegalDoc, LegalLanguage } from './types.ts'

const ko = (): LegalDoc => ({
  title: '개인정보 처리방침',
  intro: [
    `${operatorText('name', 'ko')}(이하 "운영자")는 Archibe 이용자의 개인정보를 이 방침에 따라 처리합니다.`,
    `시행일: ${operatorText('effectiveDate', 'ko')}`,
  ],
  sections: [
    {
      title: '1. 처리하는 정보와 목적',
      table: {
        head: ['언제', '정보', '목적'],
        rows: [
          ['Google 또는 카카오로 로그인할 때', '로그인 식별번호, 이름 또는 별명, 이메일, 프로필 사진 (로그인 서비스가 전달한 것만)', '가입과 로그인'],
          ['가입할 때', '아이디, 이용 목적, 소속(선택), 약관 동의와 나이 확인 기록', '계정 만들기, 동의 확인'],
          ['프로필을 쓸 때 (선택)', '프로필 사진, 소개, MBTI, 외부 링크', '프로필 표시'],
          ['성향 검사를 할 때 (선택)', '답변으로 계산한 성향 결과', '성향 결과 표시, 비슷한 이용자 추천'],
          ['건축물을 보고 고를 때', '검색 문장, 좋아요와 넘기기 기록, 보드, 분석한 취향', '건축물 추천, 리포트 만들기'],
          ['리포트를 만들 때', '리포트 글 (이전에 만든 이미지는 삭제할 때까지 보관)', '리포트 표시와 저장'],
          ['작업을 올릴 때 (선택)', '사진, 제목, 위치, 연도, 용도', '작업 표시, 건축 사진인지 확인'],
          ['다른 이용자와 연락할 때', '팔로우, 반응, 메시지, 차단과 신고 내용', '소통 기능, 안전한 이용'],
          ['의견을 보낼 때', '검색 문장, 의견 내용', '추천 품질 개선'],
          ['서비스를 이용할 때', '기기 정보를 알아볼 수 없게 바꾼 값, 이용 기록과 오류 기록', '새 기기 로그인 알림, 오류 확인'],
        ],
      },
      body: [
        '이 정보는 이용자와 맺은 서비스 이용 계약을 이행하는 데 필요해서 처리합니다. 선택 정보는 입력하지 않아도 다른 기능을 이용할 수 있습니다.',
        '검색 문장이나 메시지에 주민등록번호, 건강 정보 같은 민감한 정보를 쓰지 마세요.',
      ],
    },
    {
      title: '2. 다른 이용자에게 보이는 정보',
      body: ['아이디, 프로필, 팔로우 관계, 공개 작업은 다른 이용자가 볼 수 있습니다. 보드는 처음에 공개로 저장되며 보드에서 비공개로 바꿀 수 있습니다. 공개 보드에 누른 좋아요는 다른 이용자에게 아이디와 함께 보입니다. 성향 검사를 하면 다른 이용자 추천에 나타날 수 있으며 설정 > 계정에서 끌 수 있습니다. 로그인하지 않은 사람도 프로필 주소나 명함의 QR 코드로 아이디, 프로필 사진, 역할과 소속, 성향 유형, 공개한 보드를 볼 수 있습니다. 설정 > 계정에서 "발견 피드 노출"을 끄면 성향 유형은 보이지 않습니다.'],
    },
    {
      title: '3. 보관 기간과 삭제',
      table: {
        head: ['정보', '보관 기간'],
        rows: [
          ['계정, 프로필, 동의 기록, 성향 결과, 검색과 선택 기록, 보드, 리포트, 올린 작업, 의견', '탈퇴할 때까지. 탈퇴하면 바로 삭제합니다.'],
          ['프로필 사진과 작업 사진 파일', '탈퇴하면 삭제합니다. 저장소 오류로 삭제하지 못하면 다시 시도해서 삭제합니다.'],
          ['상대방에게 보낸 메시지', '탈퇴하면 작성자 정보를 지웁니다. 메시지 내용은 상대방이 탈퇴할 때까지 상대방의 대화 기록에 남습니다.'],
          ['신고 기록', '탈퇴하면 신고한 사람의 정보를 지웁니다. 신고 내용은 신고일부터 3년 동안 보관합니다.'],
          ['데이터베이스 백업', '자동 백업은 7일, 서비스를 업데이트하기 전에 만드는 백업은 최대 30일. 탈퇴 전에 만든 백업에 남은 정보도 이 기간이 지나면 삭제됩니다.'],
        ],
      },
      body: [
        '전자 파일은 복구할 수 없는 방법으로 삭제합니다. 다른 법에서 보관하도록 정한 정보는 그 기간 동안 따로 보관합니다.',
      ],
    },
    {
      title: '4. 처리를 맡긴 곳',
      table: {
        head: ['받는 곳', '맡긴 일', '지역'],
        rows: [
          ['Amazon Web Services', '서버, 데이터베이스, 파일 저장', '대한민국(서울)'],
          ['Google', '리포트 글 만들기, 올린 작업의 대표 사진 확인', '해외'],
          ['TypeSafe AI', '검색 문장에서 취향 단어 찾기', operatorText('tagServiceCountry', 'ko')],
        ],
      },
      body: ['운영자는 개인정보를 팔지 않습니다. 법에 근거가 있거나 이용자가 동의한 경우가 아니면 다른 곳에 제공하지 않습니다.'],
    },
    {
      title: '5. 해외로 보내는 정보',
      body: [
        '아래 기능을 이용할 때 필요한 정보만 암호화된 통신으로 보냅니다. 이름, 이메일, 아이디는 AI 요청에 넣지 않습니다. 다만 이용자가 직접 쓴 문장이나 사진에 들어 있으면 함께 전달될 수 있습니다.',
      ],
      table: {
        head: ['받는 곳', '국가', '보내는 때와 정보', '목적과 보관 기간', '연락처'],
        rows: [
          ['Google LLC (Gemini API)', '미국 등 Google 데이터센터가 있는 국가', '리포트를 만들 때: 고른 건축물의 특징. 작업을 올릴 때: 대표 사진 1장', '글 만들기, 건축 사진 확인. Google이 부정 이용 확인에 필요한 기간 동안 보관', 'policies.google.com/privacy'],
          ['TypeSafe AI', operatorText('tagServiceCountry', 'ko'), '취향을 문장으로 검색할 때: 검색 문장', '취향 단어 찾기. TypeSafe가 서비스 제공에 필요한 기간 동안 보관', 'typesafe.ai/privacy'],
        ],
      },
      list: [
        '거부 방법: 문장 검색과 작업 올리기를 이용하지 않으면 해당 정보가 전송되지 않습니다. 취향 분석을 마치면 리포트가 자동으로 만들어지므로, 리포트에 필요한 정보의 전송을 원하지 않으면 취향 분석을 이용하지 마세요. 모든 전송을 거부하려면 탈퇴할 수 있습니다.',
        '거부하면 해당 AI 기능을 이용할 수 없습니다. 프로필과 메시지 같은 다른 기능은 이용할 수 있습니다.',
      ],
    },
    {
      title: '6. 이용자의 권리',
      body: [
        '이용자는 자신의 정보를 보고, 고치고, 삭제하고, 처리를 멈추도록 요구할 수 있습니다. 프로필은 설정에서 직접 고칠 수 있고, 설정 > 계정에서 탈퇴할 수 있습니다.',
        `앱에서 할 수 없는 요구는 ${operatorText('contactEmail', 'ko')}로 보내 주세요. 본인인지 확인한 뒤 10일 안에 답합니다.`,
        'Google이나 카카오에 남은 로그인 연결은 각 서비스의 계정 설정에서 끊을 수 있습니다.',
      ],
    },
    {
      title: '7. 자동으로 저장되는 정보',
      body: [
        '앱은 로그인 상태와 화면 설정을 기기의 브라우저 저장소에 저장합니다. 로그아웃하면 로그인 정보가 삭제됩니다. 광고용 쿠키나 다른 회사의 이용 분석 도구는 사용하지 않습니다.',
        '어느 SNS의 링크로 왔는지 알기 위해 방문, 로그인, 리포트 만들기, 팔로우의 횟수를 날짜와 SNS별 합계로만 셉니다. 누가 했는지는 남기지 않고, 합계를 계정이나 IP 주소와 연결하지 않으며, 다른 회사에 제공하지 않습니다. 이를 위해 어느 SNS에서 왔는지를 브라우저 저장소에 저장하고, 이 정보는 탭을 닫으면 지워집니다.',
        '글꼴과 일부 건축 사진은 외부 서버에서 직접 불러옵니다. 이때 그 서버에 이용자의 IP 주소와 브라우저 정보가 전달될 수 있습니다.',
      ],
    },
    {
      title: '8. 안전하게 지키는 방법',
      list: [
        '암호화된 통신(HTTPS)을 사용합니다.',
        '비밀번호는 원래 값을 알 수 없게 바꾸어 저장합니다.',
        '관리 화면은 허용된 사람만 볼 수 있고 관리 작업을 기록합니다.',
      ],
    },
    {
      title: '9. 나이 제한',
      body: ['서비스는 만 18세 이상만 이용할 수 있습니다. 만 18세 미만의 정보가 있는 것을 알게 되면 삭제합니다.'],
    },
    {
      title: '10. 개인정보 보호책임자와 도움받을 곳',
      list: [
        `개인정보 보호책임자: ${operatorText('privacyOfficer', 'ko')}`,
        `연락처: ${operatorText('contactEmail', 'ko')}`,
        '개인정보침해 신고센터: privacy.kisa.or.kr, 국번 없이 118',
        '개인정보 분쟁조정위원회: www.kopico.go.kr, 1833-6972',
      ],
    },
    {
      title: '11. 방침의 변경',
      body: ['방침을 바꾸면 시행 7일 전부터 앱에서 알립니다. 이용자의 권리에 중요한 변경은 30일 전부터 알립니다.'],
    },
  ],
})

const en = (): LegalDoc => ({
  title: 'Privacy Policy',
  intro: [
    `${operatorText('name', 'en')} (the "operator") handles the personal data of Archibe users as described here. If the Korean and English versions differ, the Korean version applies.`,
    `Effective date: ${operatorText('effectiveDate', 'en')}`,
  ],
  sections: [
    {
      title: '1. What we handle and why',
      table: {
        head: ['When', 'Data', 'Purpose'],
        rows: [
          ['You log in with Google or Kakao', 'Login ID number, name or nickname, email, profile photo (only what the login service passes on)', 'Sign-up and login'],
          ['You sign up', 'ID, purpose of use, affiliation (optional), record of your agreement and age confirmation', 'Creating the account, proof of agreement'],
          ['You fill in your profile (optional)', 'Profile photo, introduction, MBTI, external links', 'Showing the profile'],
          ['You take the personality assessment (optional)', 'Result calculated from your answers', 'Showing the result, suggesting similar people'],
          ['You look at and choose buildings', 'Search text, likes and skips, boards, analysed taste', 'Recommendations and reports'],
          ['You make a report', 'Report text (images made earlier are kept until deleted)', 'Showing and saving the report'],
          ['You upload work (optional)', 'Photos, title, location, year, use', 'Showing the work, checking that it is architecture'],
          ['You contact other users', 'Follows, reactions, messages, blocks and reports of abuse', 'Social features, safety'],
          ['You send feedback', 'Search text, your comment', 'Improving recommendations'],
          ['You use the service', 'Device information turned into an unreadable value, usage and error records', 'New-device login alerts, finding errors'],
        ],
      },
      body: [
        'We handle this data because it is needed to provide the service you signed up for. You can use other features without giving the optional data.',
        'Do not write sensitive data, such as national ID numbers or health information, in searches or messages.',
      ],
    },
    {
      title: '2. What other users can see',
      body: ['Other users can see your ID, profile, follows and published work. Boards are saved as public at first; you can make each one private. A like you give to a public board is shown to other users with your ID. If you take the personality assessment, you can appear in suggestions to other users; you can turn this off in Settings > Account. People who are not logged in can also see your ID, photo, role and affiliation, personality type and public boards through your profile address or business card QR code. The type is hidden when you turn off "Show me in discovery" in Settings > Account.'],
    },
    {
      title: '3. How long we keep it',
      table: {
        head: ['Data', 'Period'],
        rows: [
          ['Account, profile, agreement record, personality result, searches and choices, boards, reports, uploaded work, feedback', 'Until you delete your account, then deleted at once.'],
          ['Files of profile photos and work photos', 'Deleted when you delete your account. If the storage fails, we try again until they are deleted.'],
          ['Messages you sent', 'When you delete your account, we remove the author. The text stays in the other person\'s conversation until that person deletes their account.'],
          ['Reports of abuse', 'When you delete your account, we remove who made the report. The content is kept for 3 years from the date of the report.'],
          ['Database backups', 'Automatic backups: 7 days. Backups made before a service update: up to 30 days. Data left in backups made before you deleted your account is deleted after this period.'],
        ],
      },
      body: ['Files are deleted so that they cannot be restored. Data that another law requires us to keep is stored separately for that period.'],
    },
    {
      title: '4. Who processes data for us',
      table: {
        head: ['Recipient', 'Task', 'Region'],
        rows: [
          ['Amazon Web Services', 'Servers, database, file storage', 'Republic of Korea (Seoul)'],
          ['Google', 'Making report text, checking the cover photo of uploaded work', 'Abroad'],
          ['TypeSafe AI', 'Finding taste words in search text', operatorText('tagServiceCountry', 'en')],
        ],
      },
      body: ['We do not sell personal data. We give it to others only where the law allows it or you agree.'],
    },
    {
      title: '5. Data sent abroad',
      body: ['We send only the data a feature needs, over an encrypted connection, when you use that feature. We do not put your name, email or ID in AI requests, but they can be included if you write them in your text or show them in a photo.'],
      table: {
        head: ['Recipient', 'Country', 'When and what', 'Purpose and period', 'Contact'],
        rows: [
          ['Google LLC (Gemini API)', 'United States and other countries with Google data centres', 'When a report is made: features of the buildings you chose. When you upload work: its cover photo', 'Making text, checking for architecture. Kept by Google as long as needed to detect abuse', 'policies.google.com/privacy'],
          ['TypeSafe AI', operatorText('tagServiceCountry', 'en'), 'When you search with a sentence: the search text', 'Finding taste words. Kept by TypeSafe as long as needed to provide its service', 'typesafe.ai/privacy'],
        ],
      },
      list: [
        'How to refuse: if you do not search with a sentence or upload work, that data is not sent. A report is made automatically when a taste analysis ends, so do not use the taste analysis if you do not want the report data sent. To refuse all transfers, you can delete your account.',
        'If you refuse, you cannot use that AI feature. Other features, such as your profile and messages, still work.',
      ],
    },
    {
      title: '6. Your rights',
      body: [
        'You can ask to see, correct or delete your data, or to stop its processing. You can edit your profile in Settings and delete your account in Settings > Account.',
        `For anything the app cannot do, write to ${operatorText('contactEmail', 'en')}. We confirm that it is you and answer within 10 days.`,
        'You can remove the login connection that remains at Google or Kakao in that service\'s account settings.',
      ],
    },
    {
      title: '7. Data stored automatically',
      body: [
        'The app keeps your login state and display settings in your browser\'s storage. Logging out removes the login data. We use no advertising cookies or analytics tools from other companies.',
        'To learn which social media links people come from, we count visits, logins, reports made and follows, only as totals per day and social media service. We do not record who did it, do not link the totals to an account or IP address, and do not give them to other companies. For this, the app keeps the service you came from in your browser\'s storage; it is removed when you close the tab.',
        'Fonts and some building photos load directly from external servers. Those servers can receive your IP address and browser information.',
      ],
    },
    {
      title: '8. How we protect it',
      list: [
        'We use encrypted connections (HTTPS).',
        'Passwords are stored in a form that cannot be read back.',
        'Only permitted people can open the admin screens, and admin actions are recorded.',
      ],
    },
    {
      title: '9. Age limit',
      body: ['You must be 18 or older to use the service. If we learn that we hold data of a person under 18, we delete it.'],
    },
    {
      title: '10. Privacy officer and where to get help',
      list: [
        `Privacy officer: ${operatorText('privacyOfficer', 'en')}`,
        `Contact: ${operatorText('contactEmail', 'en')}`,
        'Personal information infringement report centre (Korea): privacy.kisa.or.kr, phone 118',
        'Personal Information Dispute Mediation Committee (Korea): www.kopico.go.kr, phone 1833-6972',
      ],
    },
    {
      title: '11. Changes',
      body: ['We announce changes in the app 7 days before they take effect, and 30 days before for changes that matter to your rights.'],
    },
  ],
})

export const privacyDoc = (language: LegalLanguage): LegalDoc => (language === 'en' ? en() : ko())

import { operatorText } from './operator.ts'
import type { LegalDoc, LegalLanguage } from './types.ts'

const ko = (): LegalDoc => ({
  title: '이용약관',
  intro: [
    `이 약관은 ${operatorText('name', 'ko')}(이하 "운영자")가 제공하는 Archibe(이하 "서비스")를 이용할 때 운영자와 이용자의 권리와 의무를 정합니다.`,
    `시행일: ${operatorText('effectiveDate', 'ko')}`,
  ],
  sections: [
    {
      title: '1. 서비스 내용',
      body: ['서비스는 건축 사진에 대한 이용자의 반응을 바탕으로 취향을 분석하고 다음 기능을 제공합니다.'],
      list: [
        '건축물 추천과 보드 저장',
        '취향 리포트와 리포트 이미지 생성',
        '프로필, 성향 검사, 다른 이용자 찾기와 메시지',
        '본인 작업 업로드',
        '공모전 정보 안내',
      ],
    },
    {
      title: '2. 가입과 이용 나이',
      body: [
        '서비스는 만 18세 이상만 이용할 수 있습니다. 가입할 때 만 18세 이상인지 확인합니다.',
        '이용자가 만 18세 미만인 사실을 확인하면 운영자는 계정을 정지하거나 삭제할 수 있습니다.',
        '이용자는 정확한 정보로 가입하고, 다른 사람의 계정을 사용하지 않아야 합니다.',
      ],
    },
    {
      title: '3. AI가 만든 결과물',
      body: ['서비스는 생성형 AI로 취향 리포트의 글과 이미지를 만듭니다. 리포트에 나온 취향 이름은 보드 이름으로 제안될 수 있습니다. 리포트의 글과 이미지에는 AI가 만들었다는 표시를 합니다.'],
      list: [
        'AI 결과물에는 사실과 다른 내용이 있을 수 있습니다. 설계, 계약, 진로, 채용처럼 중요한 결정을 할 때 유일한 근거로 사용하지 마세요.',
        '리포트 이미지는 실제 건축물의 사진이 아닙니다.',
        '비슷한 결과물이 다른 이용자에게도 만들어질 수 있습니다.',
        '결과물을 외부에 올릴 때 AI 표시를 지우고 사람이 만든 것처럼 소개하지 마세요.',
      ],
    },
    {
      title: '4. 이용자가 올린 자료',
      body: [
        '이용자가 올린 작업, 사진, 글의 저작권은 이용자나 원래 권리자에게 있습니다.',
        '이용자는 직접 만들었거나 사용할 권리가 있는 자료만 올려야 합니다.',
        '운영자는 서비스 안에서 자료를 저장하고, 크기를 바꾸고, 보여 주는 데 필요한 범위에서만 자료를 사용합니다. 자료를 홍보물에 쓰려면 따로 허락을 받습니다.',
        '자료를 삭제하거나 탈퇴하면 이 사용 권한도 끝납니다. 다만 백업에 남은 자료는 개인정보 처리방침에 적힌 기간이 지나면 삭제됩니다.',
      ],
    },
    {
      title: '5. 건축물과 공모전 정보',
      body: [
        '건축물의 사진과 정보에 대한 권리는 각 권리자에게 있습니다. 이용자는 서비스에서 본 사진을 권리자의 허락 없이 복제하거나 배포할 수 없습니다.',
        '공모전의 일정과 조건은 바뀔 수 있습니다. 지원하기 전에 주최 기관의 공고를 확인하세요.',
      ],
    },
    {
      title: '6. 하지 말아야 할 행동',
      list: [
        '다른 사람의 권리를 침해하거나 다른 사람인 것처럼 활동하는 행동',
        '괴롭힘, 혐오 표현, 음란물, 사기, 광고성 메시지를 보내는 행동',
        '자동 프로그램으로 서비스의 자료를 대량으로 모으는 행동',
        '서비스의 보안을 해치거나 정상적인 운영을 방해하는 행동',
      ],
      body: ['이를 어기면 운영자는 자료를 숨기거나 삭제하고, 이용을 제한할 수 있습니다. 급한 경우가 아니면 이유를 먼저 알리고 의견을 듣습니다.'],
    },
    {
      title: '7. 탈퇴',
      body: [
        '이용자는 설정 > 계정에서 언제든지 탈퇴할 수 있습니다. 탈퇴하면 계정과 자료가 삭제되고 되돌릴 수 없습니다.',
        '상대방에게 보낸 메시지는 상대방의 대화 기록에 작성자 이름 없이 남습니다. 자세한 내용은 개인정보 처리방침에 있습니다.',
      ],
    },
    {
      title: '8. 서비스와 약관의 변경',
      body: [
        '운영자가 서비스의 중요한 기능을 바꾸거나 서비스를 끝낼 때는 미리 앱에서 알립니다.',
        '약관을 바꿀 때는 시행 7일 전부터 알립니다. 이용자에게 불리한 변경은 30일 전부터 알리고, 다시 동의를 받습니다. 동의하지 않는 이용자는 탈퇴할 수 있습니다.',
      ],
    },
    {
      title: '9. 책임',
      body: [
        '운영자는 천재지변처럼 운영자가 막을 수 없는 이유로 생긴 손해에는 책임을 지지 않습니다.',
        '운영자의 고의나 과실로 이용자에게 손해가 생기면 관련 법에 따라 책임을 집니다. 이 약관은 법에서 정한 이용자의 권리를 제한하지 않습니다.',
      ],
    },
    {
      title: '10. 준거법과 분쟁',
      body: [
        '이 약관에는 대한민국 법을 적용합니다. 분쟁이 생기면 민사소송법에서 정한 법원에서 해결합니다.',
        `문의: ${operatorText('contactEmail', 'ko')}`,
      ],
    },
  ],
})

const en = (): LegalDoc => ({
  title: 'Terms of Service',
  intro: [
    `These terms set out the rights and duties of ${operatorText('name', 'en')} (the "operator") and of people who use Archibe (the "service"). If the Korean and English versions differ, the Korean version applies.`,
    `Effective date: ${operatorText('effectiveDate', 'en')}`,
  ],
  sections: [
    {
      title: '1. The service',
      body: ['The service reads your taste from how you react to photos of buildings, and offers:'],
      list: [
        'building recommendations and boards',
        'a taste report and a report image',
        'a profile, a personality assessment, finding other people, and messages',
        'uploads of your own work',
        'information about competitions',
      ],
    },
    {
      title: '2. Sign-up and age',
      body: [
        'You must be 18 or older to use the service. We ask you to confirm this when you sign up.',
        'If we learn that a user is under 18, we may suspend or delete the account.',
        'Sign up with correct information and do not use another person\'s account.',
      ],
    },
    {
      title: '3. Content made by AI',
      body: ['The service uses generative AI to write taste reports and make report images. The taste name in a report can be suggested as a board name. Report text and images are labelled as made by AI.'],
      list: [
        'AI content can be wrong. Do not use it as the only basis for an important decision about design, contracts, careers or hiring.',
        'A report image is not a photo of a real building.',
        'Other users may receive similar content.',
        'When you post the content elsewhere, do not remove the AI label and present it as made by a person.',
      ],
    },
    {
      title: '4. What you upload',
      body: [
        'Copyright in the work, photos and text you upload stays with you or the original owner.',
        'Upload only material you made or have the right to use.',
        'We use it only as needed to store, resize and show it inside the service. We ask you separately before using it in promotion.',
        'This permission ends when you delete the material or your account. Copies in backups are deleted after the period given in the privacy policy.',
      ],
    },
    {
      title: '5. Building and competition information',
      body: [
        'Rights in building photos and information belong to their owners. Do not copy or distribute the photos without the owner\'s permission.',
        'Competition dates and conditions can change. Check the organiser\'s notice before you apply.',
      ],
    },
    {
      title: '6. What you must not do',
      list: [
        'violate another person\'s rights or pretend to be someone else',
        'send harassment, hate speech, obscene material, fraud or advertising',
        'collect the service\'s material in bulk with automated tools',
        'harm the security or the normal operation of the service',
      ],
      body: ['If you do, we may hide or delete material and limit your use. Unless it is urgent, we first tell you why and hear your side.'],
    },
    {
      title: '7. Deleting your account',
      body: [
        'You can delete your account at any time in Settings > Account. Your account and material are deleted and cannot be restored.',
        'Messages you sent stay in the other person\'s conversation without your name. The privacy policy gives the details.',
      ],
    },
    {
      title: '8. Changes',
      body: [
        'We announce important changes to the service, or its end, in the app beforehand.',
        'We announce changes to these terms 7 days before they take effect. Changes that are unfavourable to you are announced 30 days before, and we ask for your agreement again. If you do not agree, you can delete your account.',
      ],
    },
    {
      title: '9. Liability',
      body: [
        'We are not liable for damage caused by events we cannot prevent, such as natural disasters.',
        'We are liable under the applicable law for damage we cause intentionally or by negligence. These terms do not limit the rights the law gives you.',
      ],
    },
    {
      title: '10. Law and disputes',
      body: [
        'The law of the Republic of Korea applies. Disputes go to the court set by the Korean Civil Procedure Act.',
        `Contact: ${operatorText('contactEmail', 'en')}`,
      ],
    },
  ],
})

export const termsDoc = (language: LegalLanguage): LegalDoc => (language === 'en' ? en() : ko())

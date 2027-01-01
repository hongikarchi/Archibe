import ReactCrop from 'react-image-crop'
import 'react-image-crop/dist/ReactCrop.css'
import Modal from '../../components/Modal.tsx'
import btn from '../../components/Button.module.css'
import w from '../../components/Window.module.css'
import s from './ImageEditModal.module.css'

/* Photo crop sheet. A tap outside is ignored: a crop drag that ends outside the
 * panel fires a click on the backdrop. */
export default function ImageEditModal({ editTarget, crop, setCrop, rotateBy, closeEdit, applyEdit, uploadState, errorMsg, t }) {
  // applyEdit cannot be called off once it runs, so closing then would only
  // look like a cancel.
  const converting = uploadState === 'converting'

  return (
    <Modal
      open
      portal
      zIndex={9999}
      closeOnBackdrop={false}
      onClose={converting ? () => {} : closeEdit}
      title={t('uploadWork.edit.title')}
      closeLabel={t('modalB3.close')}
    >
      <p className={w.text}>{t('uploadWork.edit.hint')}</p>

      <div className={s.crop}>
        <ReactCrop
          crop={crop}
          onChange={(_pixelCrop, percentCrop) => setCrop(percentCrop)}
          aspect={undefined}
        >
          <img src={editTarget.previewUrl} alt={t('uploadWork.edit.title')} className={s.image} />
        </ReactCrop>
      </div>

      <div className={s.rotate}>
        <button type="button" className={btn.chip} onClick={() => rotateBy(-90)} disabled={converting}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M4 4v5h5M4.5 9A8 8 0 1 1 4 13" />
          </svg>
          {t('uploadWork.edit.rotateLeft')}
        </button>
        <button type="button" className={btn.chip} onClick={() => rotateBy(90)} disabled={converting}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M20 4v5h-5M19.5 9A8 8 0 1 0 20 13" />
          </svg>
          {t('uploadWork.edit.rotateRight')}
        </button>
      </div>

      {/* Error message — the form-level one is covered by this sheet */}
      {errorMsg && <div className={w.error} role="alert">{errorMsg}</div>}

      <div className={w.actions}>
        <button type="button" className={btn.secondary} onClick={closeEdit} disabled={converting}>
          {t('uploadWork.edit.cancel')}
        </button>
        <button type="button" className={btn.cta} onClick={applyEdit} disabled={converting}>
          {t('uploadWork.edit.apply')}
        </button>
      </div>
    </Modal>
  )
}

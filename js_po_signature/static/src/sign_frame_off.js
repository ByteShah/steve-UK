import { patch } from "@web/core/utils/patch";
import { SignNameAndSignature } from "@sign/dialogs/sign_name_and_signature_dialog";

// The "Signed with Odoo Sign" frame is off by default, so the printed order stays clean.
// The signer can still tick "Frame" in the signature dialog.
patch(SignNameAndSignature.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.props.frame) {
            this.state.activeFrame = false;
        }
    },
});

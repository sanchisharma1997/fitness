import UIKit
import Capacitor

// The one screen of the app: the website, plus what an iPhone needs to match the Android app.
class MainViewController: CAPBridgeViewController {
    // Tells the website what this build can do, at the end of the browser's name (phone.js reads it). A build made
    // without Firebase's settings file has no "push", and one made without the Google iOS client ID has no "google":
    // Google's library closes the app if someone signs in without it.
    override func instanceDescriptor() -> InstanceDescriptor {
        let descriptor = super.instanceDescriptor()
        var name = "FitnessSquadApp v2"
        if AppDelegate.firebaseSettings != nil { name += " push" }
        if Self.hasGoogleAddress { name += " google" }
        descriptor.appendedUserAgentString = name
        return descriptor
    }

    override func capacitorDidLoad() {
        // iPhones have no back button: swiping from the left edge goes back a page, like Android's back gesture.
        webView?.allowsBackForwardNavigationGestures = true
        // From iOS 26 the top and bottom of a page are blurred. Our coloured bars already fill those places.
        if #available(iOS 26.0, *) {
            webView?.scrollView.topEdgeEffect.isHidden = true
            webView?.scrollView.bottomEdgeEffect.isHidden = true
        }
    }

    // Where Google sends people back to: the iOS client ID, reversed. "not-set" is the project's placeholder.
    private static var hasGoogleAddress: Bool {
        let types = Bundle.main.object(forInfoDictionaryKey: "CFBundleURLTypes") as? [[String: Any]] ?? []
        let schemes = types.flatMap { $0["CFBundleURLSchemes"] as? [String] ?? [] }
        return schemes.contains { $0.hasPrefix("com.googleusercontent.apps.") && !$0.hasSuffix(".not-set") }
    }
}

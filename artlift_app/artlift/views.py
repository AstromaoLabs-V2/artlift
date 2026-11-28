import os
from django.db import connection, transaction
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated, IsAdminUser, AllowAny
from rest_framework.response import Response
from rest_framework import status, viewsets
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.parsers import MultiPartParser, FormParser
from django.db.models import F, Count

import uuid
import mimetypes

from supabase import create_client, Client

from .models import Artist, ArtworkDetails, CartItem, Follow, Like, User, APIKey, Artwork, Comment, Category
from .serializers import ArtistSerializer, BriefArtworkSerializer, CartSerializer,  CommentCreateSerializer, CommentSerializer, FollowerSerializer, FollowingSerializer, LikeSerializer, UserSerializer, APIKeySerializer, ArtworkSerializer, LoginSerializer, GoogleAuthSerializer, CategorySerializer
from .permissions import HasAPIKey

#views for APIKeys. feel free to ask me. -kai
class APIKeyCreate(APIView): #this is for API i'm testing this first -kai
    # permission_classes = [IsAdminUser]
    authentication_classes = []
    permission_classes = [HasAPIKey]

    def post(self, request):
        serializer = APIKeySerializer(data = request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class APIKeyList(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        keys = APIKey.objects.all()
        serializer = APIKeySerializer(keys, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

class APIKeyDetail(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request, key):
        try: 
            api_key = APIKey.objects.get(key=key)
            serializer = APIKeySerializer(api_key)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except APIKey.DoesNotExist:
            return Response({"error": "API key not found"}, status=status.HTTP_404_NOT_FOUND)
        
    def delete(self, request, key):
        try:
            api_key = APIKey.objects.get(key=key)
            return Response({"message": "API key deleted"}, status=status.HTTP_204_NO_CONTENT)
        except APIKey.DoesNotExist:
            return Response({"error": "API key not found"}, status=status.HTTP_404_NOT_FOUND)

class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'login'

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            user = serializer.validated_data['user']

            refresh = RefreshToken.for_user(user)
            access_token = str(refresh.access_token)

            response = Response({
                "user": UserSerializer(user).data,
                "refresh": str(refresh),
                "access": access_token,  
            })

            
            response.set_cookie(
            key="access_token",
            value=str(refresh.access_token),
            httponly=True,
            samesite="lax",
            secure=False,   #to be True in prod -kai
            domain="localhost", #to edited in prod -kai     
            max_age=3600,          #will be edited in prod -kai
            )

            return response

        return Response(serializer.errors, status=400)

class GoogleLoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'google-login'

    def post(self, request):
        serializer = GoogleAuthSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=400)

        payload = serializer.validated_data['credential']
        google_sub = payload['sub']
        email = payload['email']

        user = User.objects.filter(google_sub=google_sub).first()

        if not user:
            # Never attach a Google login to an existing email/password account
            # just because the email matches: normal signup does not verify
            # emails, so that account may have been created by someone else.
            if User.objects.filter(email__iexact=email).exists():
                return Response(
                    {"error": "An account with this email already exists. "
                              "Please log in with your username and password."},
                    status=status.HTTP_409_CONFLICT,
                )
            else:
                base_username = email.split('@')[0]
                username = base_username
                suffix = 1
                while User.objects.filter(username=username).exists():
                    username = f"{base_username}{suffix}"
                    suffix += 1

                user = User(
                    username=username,
                    email=email,
                    google_sub=google_sub,
                    auth_provider="google",
                )
                user.set_unusable_password()
                user.save()

        refresh = RefreshToken.for_user(user)
        access_token = str(refresh.access_token)

        response = Response({
            "user": UserSerializer(user).data,
            "refresh": str(refresh),
            "access": access_token,
        })

        response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=False,   #to be True in prod -kai
        domain="localhost", #to edited in prod -kai
        max_age=3600,          #will be edited in prod -kai
        )

        return response

class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        response = Response({"detail": "Logged out successfully"})
        response.delete_cookie("access_token", domain="localhost")
        return response

class UserListCreateView(generics.ListCreateAPIView):
    permission_classes = [AllowAny]
    throttle_scope = 'signup'

    def get(self, request): #to be removed this should be for admin only
        users = User.objects.all()
        serializer = UserSerializer(users, many=True)
        return Response(serializer.data)
    
    def post(self, request):
        serializer = UserSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            refresh = RefreshToken.for_user(user)
            access_token = str(refresh.access_token)
            refresh_token = str(refresh)

            response = Response({
                "user": UserSerializer(user).data
            }, status=201)

            response.set_cookie(
                key="access_token",
                value=access_token,
                httponly=True,
                secure=True,       
                samesite="Lax",
                max_age=60*15     
            )
            response.set_cookie(
                key="refresh_token",
                value=refresh_token,
                httponly=True,
                secure=False,       #to be edited in prod -kai
                samesite="Lax",
                max_age=60*60*24*7 #age to be edited in prod -kai
            )

            return response

        return Response(serializer.errors, status=400)

class UserDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        serializer = UserSerializer(user)
        return Response(serializer.data)
    
    def patch(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        serializer = UserSerializer(user, data=request.data, partial=True)
        if serializer.is_valid():
            user = serializer.save()
            return Response(UserSerializer(user).data)
        return Response(serializer.errors, status=400)

    def delete(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        user.delete()
        return Response(status=204)

class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response(
            {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "artist": {
                "id": user.artist.id,
                "img": getattr(user.artist, "img", ""),  
                "bg": getattr(user.artist, "bg", ""),    
            } if hasattr(user, "artist") else None
        }
        )

class CurrentArtistView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        
        if not hasattr(user, "artist"):
            return Response(
                {"detail": "Artist profile not found for this user."}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        artist = user.artist
        data = ArtistSerializer(artist).data

        data['email'] = user.email
        return Response(data, status=status.HTTP_200_OK)

class ArtistListView(APIView):

    def get(self, request):
        artists = Artist.objects.all()
        return Response(ArtistSerializer(artists, many=True).data)
    
class ArtistCreateView(APIView):

    permission_classes = [IsAuthenticated]  

    def post(self, request):
        img_file = request.FILES.get("file")
        bg_file = request.FILES.get("file2")
        
        user=request.user

        if hasattr(user, "artist"):
            return Response({"detail": "Artist profile already exists."}, status=status.HTTP_400_BAD_REQUEST)

        img_url = upload_to_supabase_profile(img_file) if img_file else ""
        bg_url = upload_to_supabase_profile(bg_file) if bg_file else ""

        artist = Artist.objects.create(
            user = user,
            img = img_url,
            bg = bg_url
        )

        serializer = ArtistSerializer(artist)
        return Response(serializer.data, status=201)

class ArtistDetailView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        artist = get_object_or_404(Artist, pk=pk)
        return Response(ArtistSerializer(artist).data)
    
    def patch(self, request, pk):
        artist = get_object_or_404(Artist, pk=pk)

        if artist.user != request.user:
            return Response(
                {"detail": "You are not allowed to edit this profile."},
                status=status.HTTP_403_FORBIDDEN
            )

        img_file = request.FILES.get('img')
        bg_file = request.FILES.get('bg')

        data = request.data.copy()

        if img_file:
            data['img'] = upload_to_supabase(img_file)

        if bg_file:
            data['bg'] = upload_to_supabase(bg_file)
        
        new_email = data.pop('email', None)

        if new_email and new_email != artist.user.email:
            if isinstance(new_email, list):
                new_email = new_email[0]
            if User.objects.filter(email=new_email).exclude(id=artist.user.id).exists():
                return Response(
            {"email": "This email is already in use"}, 
            status=status.HTTP_400_BAD_REQUEST
        )

            artist.user.email = new_email
            artist.user.save()

        serializer = ArtistSerializer(artist, data=data, partial=True)
        
        if serializer.is_valid():
            serializer.save()
            
            response_data = ArtistSerializer(artist).data
            response_data['email'] = artist.user.email
            
            return Response(response_data, status=status.HTTP_200_OK)
    
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    def delete(self, request, pk):
        artist = get_object_or_404(Artist, pk=pk)
        artist.delete()
        return Response(status=204)
    
class ShortArtworkDetailsViewByUser(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        artworks = list(
    Artwork.objects
    .filter(artist__user=request.user)
    .annotate(likes_count=Count('likes'))
    .values(
        'id',
        'title',
        'img',
        'likes_count',
        'artist__id',
        'artist__user__username',
    )
)

        return Response(artworks)

def parse_category_ids(category_ids):
    """Validates raw category_ids input. Returns (parsed_ids, error_response)."""
    if len(category_ids) > 3:
        return None, Response({"error": "You can select up to 3 categories only"}, status=400)

    try:
        return [int(cid) for cid in category_ids], None
    except (TypeError, ValueError):
        return None, Response({"error": "category_ids must be numeric"}, status=400)


class CategoryListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        categories = Category.objects.all().order_by('type', 'name')
        return Response(CategorySerializer(categories, many=True).data)


class ArtworkListView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    permission_classes = [IsAuthenticated]
    # permission_classes = [AllowAny]

    def get(self, request):
        qs = Artwork.objects.filter(is_active=True)
        return Response(ArtworkSerializer(qs, many=True).data)

    def post(self, request):
        file = request.FILES.get("file")
        title = request.data.get("title")
        size = request.data.get("size", "")
        description = request.data.get("description", "")

        if not file or not title:
            return Response({"error": "Title and file are required"}, status=400)

        category_ids, error_response = parse_category_ids(request.data.getlist("category_ids"))
        if error_response:
            return error_response

        artist, _ = Artist.objects.get_or_create(user=request.user)
        img_url = upload_to_supabase(file)

        with transaction.atomic():
            artwork = Artwork.objects.create(
                artist=artist,
                title=title,
                size=size,
                img=img_url,
                description=description
            )

            if category_ids:
                artwork.categories.set(Category.objects.filter(id__in=category_ids))

            ArtworkDetails.objects.create(
                artwork=artwork,
                about=request.data.get("about", ""),
                medium=request.data.get("medium", ""),
                subject=request.data.get("subject", ""),
                year_created=request.data.get("year_created") or None
            )

        serializer = ArtworkSerializer(artwork)
        return Response(serializer.data, status=201)


class ArtworkDetailView(APIView):
    # permission_classes = [HasAPIKey]

    def get(self, request, pk):
        artwork = get_object_or_404(Artwork, pk=pk)
        return Response(ArtworkSerializer(artwork).data)
    
    def patch(self, request, pk):
        artwork = get_object_or_404(Artwork, pk=pk)

        if artwork.artist.user != request.user and not request.user.is_staff:
            return Response({"detail": "Forbidden"}, status=403)

        category_ids = (
            request.data.getlist("category_ids")
            if hasattr(request.data, "getlist")
            else request.data.get("category_ids")
        )
        about = request.data.get("about")

        if category_ids is not None:
            category_ids, error_response = parse_category_ids(category_ids)
            if error_response:
                return error_response

        serializer = ArtworkSerializer(artwork, request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            if category_ids is not None:
                artwork.categories.set(Category.objects.filter(id__in=category_ids))
            if about is not None:
                artwork.details.about = about
                artwork.details.save(update_fields=["about"])
            return Response(ArtworkSerializer(artwork).data)

        return Response(serializer.errors, status=400)
    
    def delete(self, request, pk):
        artwork = get_object_or_404(Artwork, pk=pk)

        if artwork.artist.user != request.user and not request.user.is_staff:
            return Response({"detail": "Forbidden"}, status=403)

        artwork.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

class DiscoverView(APIView):

    permission_classes = [AllowAny]

    def get(self, request):
        preferred_ids = []

        if request.user.is_authenticated:
            liked_category_ids = list(
                Category.objects.filter(artworks__likes__user=request.user)
                .values_list('id', flat=True)
                .distinct()
            )

            if liked_category_ids:
                preferred_ids = list(
                    Artwork.objects
                    .filter(is_active=True, categories__id__in=liked_category_ids)
                    .exclude(likes__user=request.user)
                    .distinct()
                    .order_by('?')
                    .values_list('id', flat=True)[:7]
                )

        random_ids = list(
            Artwork.objects
            .filter(is_active=True)
            .exclude(id__in=preferred_ids)
            .order_by('?')
            .values_list('id', flat=True)[:10 - len(preferred_ids)]
        )

        artwork_ids = preferred_ids + random_ids

        artworks = list(
            Artwork.objects
            .filter(id__in=artwork_ids)
            .select_related("artist__user")
            .order_by('?')
            .values(
                'id',
                'title',
                'img',
                'artist__id',
                'artist__img',
                'artist__user__username',
            )
        )

        category_rows = Category.objects.filter(artworks__id__in=artwork_ids).values(
            'artworks__id', 'id', 'name', 'type'
        )
        categories_by_artwork = {}
        for row in category_rows:
            categories_by_artwork.setdefault(row['artworks__id'], []).append({
                'id': row['id'],
                'name': row['name'],
                'type': row['type'],
            })

        for artwork in artworks:
            artwork['categories'] = categories_by_artwork.get(artwork['id'], [])

        return Response({
            "artworks" : artworks
        })
    
#this supabase for the DB conn -kai
supabase: Client = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))

def upload_to_supabase(file):
    filename = f"{uuid.uuid4()}.{file.name.split('.')[-1]}"
    content_type, _ = mimetypes.guess_type(filename)

    supabase.storage.from_("artworks").upload(
        path=filename,
        file=file.read(),
        file_options={"content-type": content_type},
    )
    #i forgot to make it media for  general rather than artworks folder HAHA

    public_url = supabase.storage.from_("artworks").get_public_url(filename)
    return public_url

def upload_to_supabase_profile(file):
    filename = f"{uuid.uuid4()}.{file.name.split('.')[-1]}"
    content_type, _ = mimetypes.guess_type(filename)

    supabase.storage.from_("artist-profiles").upload(
        path=filename,
        file=file.read(),
        file_options={"content-type": content_type},
    )
    #i forgot to make it media for  general rather than artworks folder HAHA

    public_url = supabase.storage.from_("artist-profiles").get_public_url(filename)
    return public_url

class ArtistFollowersView(APIView):

    def get(self, request, pk=None):
        artist = get_object_or_404(Artist, id=pk)

        followers = Follow.objects.filter(
            following_id=pk
        ).select_related("follower")

        serializer = FollowerSerializer(followers, many=True)
        return Response(serializer.data)

class ArtistFollowingView(APIView):

    def get(self, request, pk):
        user = get_object_or_404(User, id=pk)
        
        following = Follow.objects.filter(
            follower_id=pk
        ).select_related("following")

        serializer = FollowingSerializer(following, many=True)
        return Response(serializer.data)

class FollowView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk=None):
        follower = get_object_or_404(Artist, user=request.user)
        following = get_object_or_404(Artist, pk=pk)

        if str(follower.id) == str(following.id):
            return Response({"error": "Cannot follow yourself"}, status=status.HTTP_400_BAD_REQUEST)

        follow, created = Follow.objects.get_or_create(follower=follower, following=following)

        if not created:
            return Response({"message": "Already following"}, status=status.HTTP_200_OK)

        return Response({"message": f"You are now following {following.user.username}"}, status=status.HTTP_201_CREATED)

    def delete(self, request, pk=None):
        follower = get_object_or_404(Artist, user=request.user)
        following = get_object_or_404(Artist, pk=pk)

        if str(follower.id) == str(following.id):
            return Response({"error": "Cannot unfollow yourself"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            follow = Follow.objects.get(follower=follower, following=following)
            follow.delete()
            return Response({"message": f"You unfollowed {following.user.username}"}, status=status.HTTP_200_OK)
        except Follow.DoesNotExist:
            return Response({"message": "You are not following this user"}, status=status.HTTP_400_BAD_REQUEST)

class FollowStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
        try:
            follower = get_object_or_404(Artist, user=request.user)
            following = get_object_or_404(Artist, pk=pk)
            
            is_following = Follow.objects.filter(
                follower=follower, 
                following=following
            ).exists()
            
            return Response({
                "is_following": is_following
            }, status=status.HTTP_200_OK)
        except Artist.DoesNotExist:
            return Response(
                {"error": "Artist not found"}, 
                status=status.HTTP_404_NOT_FOUND
            )
            
class LikesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        artwork = Artwork.objects.get(pk=pk)
        likes = Like.objects.filter(artwork=artwork).select_related('user', 'artwork')

        serializer = LikeSerializer(likes, many=True, context={'request': request, 'artwork': artwork})
        user_liked = likes.filter(user=request.user).exists()
        likes_count = likes.count()
        # return Response(serializer.data)
        
        return Response({
            "logged_in_user": {
                "id": request.user.id,
                "username": request.user.username,
                "email": request.user.email
            },
            "likes": serializer.data,
            "user_liked": user_liked,
            "likes_count": likes_count,
        })

class LikeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        artwork_id = request.data.get('artwork_id')  

        if not artwork_id:
            return Response({"error": "artwork_id is required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            artwork = Artwork.objects.get(pk=artwork_id)
        except Artwork.DoesNotExist:
            return Response({"error": "Artwork not found"}, status=404)

        # this is unlike testing. took too much time here HAHA -kai
        like, created = Like.objects.get_or_create(user=user, artwork=artwork)
        if not created:
            like.delete()
            return Response({"message": f"You unliked {artwork.title}"}, status=200)

        return Response({"message": f"You liked {artwork.title}"}, status=201)

class ArtworkCommentList(APIView):
    permission_classes = [AllowAny]

    def get(self, request, artwork_id):
        comments = Comment.objects.filter(
            artwork_id=artwork_id,
            parent__isnull=True
        ).order_by("-created_at")

        return Response(CommentSerializer(comments, many=True).data)

class ArtworkCommentCreate(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, artwork_id):
        artwork = get_object_or_404(Artwork, pk=artwork_id)

        serializer = CommentCreateSerializer(data=request.data)
        if serializer.is_valid():
            comment = serializer.save(
                user=request.user,
                artwork=artwork
            )
            return Response(CommentSerializer(comment).data, status=201)

        return Response(serializer.errors, status=400)
    
class CommentDelete(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        comment = get_object_or_404(Comment, pk=pk)

        if comment.user != request.user and not request.user.is_staff:
            return Response({"detail": "Forbidden"}, status=403)

        comment.delete()
        return Response(status=204)
    
class CommentReplyCreate(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, comment_id):
        parent = get_object_or_404(Comment, pk=comment_id)
        serializer = CommentCreateSerializer(data=request.data)

        serializer = CommentCreateSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(
                user = request.user,
                artwork = parent.artwork,
                parent = parent,
            )
            return Response(serializer.data, status=201)
        return Response(serializer.errors, status=400)

class AddToCartView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CartSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        cart = serializer.save() 
        return Response(CartSerializer(cart).data, status=201)

class CartListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user

        cart = CartItem.objects.filter(
            buyer=user,
        ).order_by("-added_at")

        return Response(CartSerializer(cart, many=True).data)

